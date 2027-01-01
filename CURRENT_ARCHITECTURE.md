# CURRENT_ARCHITECTURE.md — HR Connect AI

> Read-only documentation of the **actual currently deployed architecture** (`main` @ `02dd17f`).

---

## 1. High-Level Runtime Architecture

```mermaid
flowchart LR
    Browser["User Browser (Desktop / Mobile)"] -->|HTTPS| Render["Render Web Service (Free)\nuvicorn saas.main:app :10000"]
    subgraph FastAPI["Single Python Process (FastAPI)"]
        MW["SecurityHeadersMiddleware"]
        AuthR["auth.py (SSR Forms + OAuth)"]
        PageR["pages.py (Jinja2 SSR)"]
        ApiR["api.py (37 JSON Endpoints)"]
        RL["In-Memory Rate Limiter"]
        BG["Daemon Thread\ngmail-reply-sync (300s)"]
    end
    Render --> MW --> AuthR & PageR & ApiR
    ApiR --> RL
    ApiR -->|Sync HTTP loop| Gmail["Google Gmail API v1\n(send + readonly)"]
    ApiR -->|Sync HTTP| Gemini["Gemini 2.0 Flash REST API"]
    AuthR -->|HTTPS| Brevo["Brevo / Resend HTTPS API\n(SMTP fallback)"]
    AuthR -->|HTTPS| GoogleOAuth["Google OAuth 2.0 Web"]
    BG -->|Every 300s| Gmail
    FastAPI -->|SQLAlchemy 2.0\npool_size=5| PG["Render PostgreSQL (Free)\nhr-connect-db (FORCE RLS)"]
```

*(A legacy single-user Streamlit app also exists in root files + `ui/` using local SQLite `database/emails.db`, `credentials.json`, and `token.json`, but is no longer deployed or listed in `requirements.txt`.)*

---

## 2. Authentication & Session Flow

1. **Email/Password Registration:** `POST /signup` hashes password with **Argon2id** (`time_cost=2`, `memory_cost=65536`, `parallelism=2`), creates unverified `users` row + `user_profiles` + `subscriptions` + `user_settings`, stores SHA-256 hash of single-use verification token in `email_verification_tokens` (24h expiry), sends link via Brevo/Resend HTTPS API.
2. **Email Verification:** `GET /verify-email?token=...` hashes incoming token, verifies unused + unexpired, sets `is_verified=True`, sends welcome email.
3. **Login:** `POST /login` verifies password + enforces `is_verified=True`, creates `user_sessions` row (SHA-256 hashed raw token, 168h TTL), sets **HTTP-only `Secure` `SameSite=Lax` cookie (`hc_session`)**.
4. **Google Sign-In:** `GET /auth/google/login` → HMAC-signed `state` + HTTP-only `hc_oauth_nonce` cookie → Google consent (`openid`, `userinfo.email`, `userinfo.profile`) → `GET /auth/google/callback` verifies `email_verified=True`, links/creates user, issues session cookie.
5. **CSRF Protection:** Double-submit cookie (`hc_csrf`, JS-readable) verified in constant time against `X-CSRF-Token` header or form `csrf_token` field.
6. **Password Reset:** `POST /forgot-password` (anti-enumeration generic response) → `password_reset_tokens` (1h expiry, single-use) → `POST /reset-password` revokes all active sessions.

---

## 3. Gmail API & OAuth 2.0 Implementation

- **Module:** `saas/oauth.py` + `saas/routes/auth.py`
- **OAuth Type:** Google **Web Application** OAuth 2.0 (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`).
- **Authorized Redirect URIs:**
  - `/auth/google/callback` (Sign-In)
  - `/integrations/gmail/callback` (Connect Gmail)
- **Scopes Requested (`saas/config.py`):**
  - `https://www.googleapis.com/auth/gmail.send` *(mandatory — callback rejects connection without it)*
  - `https://www.googleapis.com/auth/gmail.readonly` *(optional warning if unchecked; required for HR reply tracking)*
  - `https://www.googleapis.com/auth/userinfo.email`
  - `openid`
- **Token Storage & Isolation:**
  - `gmail_connections` table (`UNIQUE (user_id)`).
  - Both `access_token` and `refresh_token` are **Fernet-encrypted** via `SecretBox` (`TOKEN_ENCRYPTION_KEY`).
  - `prompt="consent select_account"` and `access_type="offline"` ensure refresh tokens are issued.
  - `build_user_gmail_service()` refreshes expired access tokens transparently via `google.oauth2.credentials.Credentials.refresh()` and persists the new encrypted token to PostgreSQL.
  - Disconnecting (`POST /api/gmail/disconnect`) revokes the token at Google and deletes the row.
- **No platform-owner credential sharing:** Every email send and inbox sync uses strictly the authenticated user's own `GmailConnection`.

---

## 4. Email Personalization, Attachments, Sending & Reply Sync

### Contact Import & Management
- Supports manual CRUD, bulk delete, delete all, CSV/Excel export, and bulk/individual resume assignment.
- `extract_contacts_from_upload()` supports **CSV** (`pandas.read_csv`), **Excel** (`.xlsx`/`.xls` via `openpyxl`), and **multi-contact PDF lists** (`pypdf` + regex email extraction with domain-based company inference).
- Duplicate detection per user enforced via `UNIQUE (user_id, normalized_email)`.

### Resume PDF Storage
- `validate_pdf_bytes()` enforces non-empty file, `<= 20 MB`, and genuine `%PDF-` magic header.
- Filename sanitized via regex; SHA-256 hash stored for integrity.
- **Currently stored Fernet-encrypted in PostgreSQL `resume_files.encrypted_content` (`BYTEA`)**.
- Served strictly via authenticated `/api/resumes/{id}/download` (`attachment`) and `/preview` (`inline`).

### Personalization & Approval Workflow
- **Company-wise Generator (`/generator`):** `POST /api/drafts/generate` and `/api/drafts/generate-batch` extract resume PDF text (`pypdf`, first 4 pages, max 2,400 chars), combine with company website, job role, JD, skills, and projects, and call **Gemini 2.0 Flash** (`GEMINI_API_KEY`) or a **3-template deterministic engine** grounded strictly in verified user data.
- **Dedicated Approvals (`/approvals`, alias `/preview`):** `POST /api/drafts/approve-batch` toggles approval status **without modifying or overwriting** individual subjects/bodies; enforces draft + PDF presence.
- **Master Template (`/composer`):** `POST /api/drafts/apply-all` explicitly saves one default `EmailTemplate` and re-renders unsent drafts with `{company_name}` / `{hr_name}` placeholders.

### Sending Engine (`POST /api/send/batch`)
- Runs **synchronously** inside a single HTTP request and a single `tenant_session()` DB transaction.
- Builds single-recipient `multipart/mixed` → `multipart/alternative` (plain + HTML) + PDF MIME payload (**never uses CC/BCC**).
- Uses `db.begin_nested()` savepoints so a single DB constraint failure does not roll back the RLS session context.
- On success, saves `gmail_message_id`, `gmail_thread_id`, and fetches `Message-ID` header (`rfc_message_id`) + upserts `gmail_threads`.
- Permanent duplicate lock enforced by partial unique index `idx_unique_live_sent_per_user` on `(user_id, normalized_email) WHERE send_mode = 'live' AND status = 'Sent'`.
- Retries `429/500/502/503/504` up to `max_send_retries` with exponential backoff (`min(2**attempt, 4)`s); stops batch on Gmail quota `403`.
- **Gap:** Does **not** sleep `send_delay_seconds`, does **not** enforce `batch_send_limit`, and lacks a `/api/send/test` endpoint.

### HR Reply Tracking (`saas/reply_tracker.py`)
- Polled every `SYNC_INTERVAL_SECONDS` (default `300s`) by a daemon thread inside `uvicorn`, or triggered manually via `POST /api/replies/sync`.
- Uses Gmail `history.list(startHistoryId=..., historyTypes=["messageAdded"])`, falling back to `messages.list(q="in:inbox -from:me", maxResults=50)` on initial sync or `404` expired historyId.
- Matches replies in priority order: `gmail_thread_id` → `In-Reply-To` → `References` → `sender_email`.
- Classifies via Gemini 2.0 Flash or keyword rules into `Interested`, `Interview Scheduled`, `Resume Requested`, `Rejected`, `Other`.
- Deduplicates via `UNIQUE (user_id, gmail_message_id)` + savepoint; updates `hr_contacts.status = "HR Replied"`; logs every run in `email_sync_history`.

---

## 5. Current Architectural Bottlenecks

| Bottleneck | Impact | Target Solution |
|---|---|---|
| Jinja2 SSR tightly coupled to backend routes | Slow full-page reloads, hard to build rich interactive UX (drag/drop, rich composer, live campaign progress) | **React + TypeScript + Vite + Tailwind CSS** SPA |
| Synchronous `POST /api/send/batch` in HTTP request | Request timeouts on large batches, DB connection held open during external Gmail calls, no pause/resume/cancel | **Celery + Redis** async task queue with job progress endpoint |
| Daemon thread `gmail-reply-sync` inside web process | Pauses when Render Free sleeps; duplicates/races when scaling >1 worker; no dead-letter/retry visibility | **Celery Beat + Celery Worker** |
| In-memory rate limiter (`SlidingWindowLimiter`) | Resets on every deploy/restart; not shared across multiple workers | **Redis** rate limiting |
| PDFs stored as `BYTEA` in PostgreSQL | Rapid DB bloat (20 MB max per PDF), expensive backups, higher RAM usage | Private **S3 / Cloudflare R2** object storage |
| Manual `ALTER TABLE` migrations in `saas/db.py` | No rollback history, fragile schema evolution | **Alembic** migrations |
| Render Free PostgreSQL 30-day expiry | Production data loss risk after 30 days | Managed persistent PostgreSQL (Neon / Supabase / Render Starter+) |
| `saas/routes/api.py` 1,525-line monolith | Hard to test, review, and evolve | Modular domain routers + service layer + Pydantic v2 schemas |
