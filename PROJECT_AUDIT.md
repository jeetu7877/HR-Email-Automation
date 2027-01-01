# PROJECT_AUDIT.md — HR Connect AI

> **Audit Scope:** Full read-only architecture, code, dependency, database, security, and deployment audit of `HR-Email-Automation` (**HR Connect AI**).  
> **Code Modifications Made:** None (audit only).  
> **Active Branch / HEAD:** `main` (`02dd17f`)  
> **Live Production URL:** `https://hr-connect-ai.onrender.com` (Render Free tier)

---

## 1. Executive Summary

This repository contains **two coexisting Python applications** side-by-side:

| Layer | Framework | Status | Location |
|---|---|---|---|
| **Active Production SaaS** | **FastAPI** + Jinja2 SSR + vanilla JS + SQLAlchemy 2.0 + PostgreSQL (`FORCE RLS`) | **Live on Render** | `saas/`, `render.yaml`, `Procfile` |
| **Legacy Single-User App** | **Streamlit** + local SQLite + Desktop OAuth (`InstalledAppFlow`) | **Deprecated / Uninstalled** (`streamlit` removed from `requirements.txt`) | Root (`app.py`, `config.py`, `database.py`, `email_sender.py`, `gmail_auth.py`, `resume_manager.py`), `ui/`, `.streamlit/` |

The active `saas/` backend is already well-structured conceptually for multi-tenancy (Argon2id passwords, Fernet encryption, HMAC-signed OAuth state, PostgreSQL Row Level Security, partial unique index preventing duplicate live sends, Gmail reply tracking, company-wise personalization, and dedicated `/approvals`). However, it is currently coupled to **Jinja2 HTML templates**, **synchronous in-request batch email sending**, **in-memory rate limiting**, **an in-process daemon thread for reply sync**, **PDF binaries stored in PostgreSQL `BYTEA`**, and **manual DDL migrations instead of Alembic**.

---

## 2. Repository Inventory

### Active Multi-Tenant SaaS (`saas/`)
| File | Size | Responsibility |
|---|---|---|
| `saas/main.py` | 4.0 KB | FastAPI app factory, `SecurityHeadersMiddleware`, static mount, routers, background reply-sync daemon thread, `/healthz` |
| `saas/config.py` | 6.4 KB | Frozen `Settings` dataclass from environment variables; normalizes Render `postgres://` URLs to `postgresql+psycopg://` |
| `saas/db.py` | 8.9 KB | SQLAlchemy 2.0 engine, `init_database()`, additive `ALTER TABLE` migrations, `FORCE ROW LEVEL SECURITY` policies, `tenant_session()` / `system_session()` |
| `saas/models.py` | 26.2 KB | 22 SQLAlchemy ORM models with `user_id` ownership and constraints |
| `saas/rls.sql` | 1.6 KB | Reference standalone PostgreSQL RLS SQL script (20 tables) |
| `saas/crypto.py` | 3.6 KB | Argon2id password hashing, `SecretBox` (Fernet), `SignedTokenCodec` (`itsdangerous`), SHA-256 helpers |
| `saas/security.py` | 6.1 KB | HTTP-only cookie sessions, double-submit CSRF, in-memory `SlidingWindowLimiter`, `resolve_authenticated_user()`, `log_audit()` |
| `saas/oauth.py` | 6.4 KB | Google Web OAuth 2.0 (Sign-In + Gmail Connect), token exchange, revocation, automatic access token refresh |
| `saas/storage.py` | 2.5 KB | PDF magic-byte (`%PDF-`) & size validation, filename sanitization, Fernet encryption for PostgreSQL `BYTEA` |
| `saas/plans.py` | 1.5 KB | Hardcoded `FREE`, `PRO`, and `OWNER` plan quotas (no billing yet) |
| `saas/mailer.py` | 9.5 KB | Transactional auth emails via Brevo HTTPS API → Resend HTTPS API → SMTP fallback |
| `saas/email_utils.py` | 19.0 KB | Email/URL validation, truthful drafting, `pypdf` resume text extraction, Gemini JSON generation + deterministic fallback, MIME builder (no CC/BCC), Gmail sender with retry & `threadId` / `Message-ID` capture, CSV/Excel/PDF contact import parser |
| `saas/reply_tracker.py` | 20.3 KB | Gmail `history.list` / `messages.list` inbox sync, RFC body/header parser, priority matcher (`threadId` → `In-Reply-To` → `References` → `sender_email`), Gemini + rule-based reply classifier, deduped storage, `EmailSyncHistory` |
| `saas/routes/auth.py` | 28.0 KB | HTML SSR auth pages + POST form handlers + Google Sign-In + Gmail Connect callbacks + `/api/gmail/disconnect` |
| `saas/routes/pages.py` | 12.0 KB | 13 authenticated Jinja2 SSR page routes (`/dashboard`, `/contacts`, `/resumes`, `/composer`, `/preview`, `/approvals`, `/send-center`, `/sent-emails`, `/analytics`, `/generator`, `/replies`, `/gmail`, `/profile`, `/settings`) |
| `saas/routes/api.py` | 70.0 KB | **1,525-line monolith** containing 37 REST API endpoints |
| `saas/templates/*.html` | ~155 KB | 22 Jinja2 templates + inline `<script>` JS calling `/api/*` |
| `saas/static/css/app.css` | 14.4 KB | Responsive design system (dark teal `#003B3B` + purple `#5638F5` + `#F6F7FC`) |
| `saas/static/js/app.js` | 3.2 KB | `apiFetch()` CSRF wrapper, `toast()`, `esc()`, drawer, modal helpers |

### Legacy Single-User Streamlit Stack (Preserved for Reference)
- Root files: `app.py` (14.7 KB), `config.py` (6.4 KB), `database.py` (70.3 KB), `email_sender.py` (16.1 KB), `gmail_auth.py` (8.3 KB), `resume_manager.py` (16.7 KB), `.streamlit/config.toml`
- UI package: `ui/components.py`, `ui/theme.py` (53.2 KB), `ui/pages/*` (10 page modules)
- Local data (gitignored): `database/emails.db` (1.22 MB), `database/saas_local.db` (426 KB), `contacts/hr_contacts.csv`, `resumes/library/resume.pdf`, `.env`, `credentials.json`, `token.json`

### Tooling, Tests, & Deployment
- `scripts/migrate_sqlite_to_postgres.py` (9.6 KB) — Legacy SQLite → PostgreSQL owner migration (**contains schema-column mismatches**, see `DATABASE_MIGRATION_PLAN.md`)
- `tests/` — `test_core.py` (13 tests, legacy), `test_saas.py` (5 tests), `test_replies_and_personalization.py` (4 tests) = **22 total tests**
- `requirements.txt` (21 packages, unpinned `>=`), `requirements-dev.txt`
- `render.yaml` & `Procfile` (Render Singapore Free web service + Free PostgreSQL)

---

## 3. Dependency Audit (`requirements.txt`)

| Category | Packages | Notes |
|---|---|---|
| Web / API | `fastapi>=0.115.0`, `uvicorn[standard]>=0.30.0`, `python-multipart>=0.0.12` | **Reuse** |
| Templating | `jinja2>=3.1.4` | **Remove** after React migration (keep only if transactional emails switch from inline HTML strings to Jinja templates) |
| DB | `sqlalchemy>=2.0.35`, `psycopg[binary]>=3.2.0` | **Reuse**; **add** `alembic` |
| Auth / Crypto | `argon2-cffi>=23.1.0`, `cryptography>=43.0.0`, `itsdangerous>=2.2.0`, `email-validator>=2.1.0` | **Reuse** |
| HTTP / AI | `httpx>=0.27.0` | **Reuse** (used for Google OAuth, Brevo/Resend, Gemini REST API) |
| Files / Import | `pandas>=2.2.0`, `openpyxl>=3.1.2`, `pypdf>=4.0.0` | **Reuse** (consider moving heavy imports to Celery workers or lightweight `csv` + `openpyxl`) |
| Google / Gmail | `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `google-auth-httplib2` | **Reuse** (`google-auth-oauthlib` only needed by legacy `gmail_auth.py`; can drop after legacy removal) |
| Config | `python-dotenv>=1.0.1` | **Reuse** (or upgrade to `pydantic-settings`) |
| Missing for Target Stack | `celery[redis]`, `redis`, `alembic`, `boto3` (optional S3/R2), `slowapi` or Redis rate limiter, `sentry-sdk` (optional) | **Add** during upgrade |

Note: Python `3.11.9` triggers a `google.api_core` deprecation warning (EOL `2027-10-24`) — plan upgrade to Python `3.12`.

---

## 4. Feature-by-Feature Disposition Matrix

| Feature | Current Implementation | Disposition | Rationale & Target Action |
|---|---|---|---|
| **Multi-tenant Auth (Email/PW + Verify + Reset)** | `saas/routes/auth.py` (HTML 303 redirects + Argon2id + hashed single-use tokens) | **Improve** | Reuse crypto/token/mailer logic; replace form redirects with JSON REST APIs (`/api/v1/auth/*`) for React SPA; fix signup enumeration leak. |
| **Google Sign-In (Web OAuth 2.0)** | `saas/oauth.py` + `saas/routes/auth.py` | **Preserve** | Production-ready Web OAuth flow with HMAC `state` + nonce cookie. Adapt final redirect to React SPA origin. |
| **Per-User Gmail Connect (OAuth 2.0)** | `saas/oauth.py` (`gmail.send` + `gmail.readonly`, Fernet refresh tokens) | **Preserve** | Strong per-user isolation and auto-refresh. Add JSON status endpoint + Celery-safe token refresh helper. |
| **Legacy Desktop OAuth (`gmail_auth.py`)** | `InstalledAppFlow` + `token.json` / `credentials.json` | **Replace** | Incompatible with cloud multi-tenant SaaS. Archive/remove after confirming local migration is complete. |
| **HR Contact Management (CRUD + Search + Filter + Bulk Delete)** | `saas/routes/api.py` + `contacts.html` | **Preserve** | Complete backend logic; refactor out of 1,525-line router into `contacts` router + service; add pagination (`limit`/`offset` or cursor). |
| **CSV / Excel / PDF Contact Import** | `saas/email_utils.py:extract_contacts_from_upload` | **Improve** | Reuse parser; move large imports to Celery task + add explicit invalid-email/duplicate summary report + formula-injection neutralization on export. |
| **Private Resume Management (PDF)** | `saas/storage.py` (Fernet-encrypted `BYTEA` in PostgreSQL) | **Improve** | Keep validation (`%PDF-`, SHA-256, max 20 MB) & auth-gated download; migrate binary storage from PostgreSQL `BYTEA` to **private S3 / Cloudflare R2** with short-lived server-proxied or signed access. |
| **Company-Wise Personalized Email Generation** | `saas/email_utils.py:generate_ai_email_draft` (Gemini 2.0 Flash + deterministic engine) | **Improve** | Preserve truthful grounding rules; move Gemini API key to `x-goog-api-key` header; run batch generation asynchronously via **Celery** with progress tracking and quota enforcement (`ai_used_today` / `ai_generations` currently **not enforced**!). |
| **Dedicated Email Approvals (`/approvals`)** | `POST /api/drafts/approve-batch` + `preview.html` | **Preserve** | Non-destructive approval preserving unique drafts per company. Rebuild UI cleanly in React. |
| **Master Template (`apply-all`)** | `POST /api/drafts/apply-all` + `EmailTemplate` model | **Improve** | Add missing `/api/v1/templates` CRUD endpoints so users can manage multiple named templates. |
| **Test Email Verification Mode** | **Missing in `saas/`** (only existed in legacy Streamlit; DB has `test_email_address` / `test_verified_at` columns unused!) | **Improve** | Implement `POST /api/v1/send/test` sending 1 real test email to the user's own Gmail and setting `test_verified_at`. |
| **Email Sending Engine (Batch + Retry + Dedup)** | Synchronous `POST /api/send/batch` inside single DB transaction | **Replace** | Keep MIME builder (no CC/BCC), partial unique index, and savepoint pattern, **but replace synchronous HTTP loop** with **Celery background task** enforcing `batch_send_limit`, `send_delay_seconds`, pause/resume/cancel, and real-time job progress polling/SSE. |
| **HR Email Reply Tracking & AI Classification** | `saas/reply_tracker.py` + daemon thread in `saas/main.py` | **Improve** | Preserve matching priority (`threadId` → `In-Reply-To` → `References` → `sender_email`), dedup constraint, and classifier. **Replace daemon thread** with **Celery Beat + Celery Worker** for reliable multi-replica scheduling; add `logging` config and move Gemini key to header. |
| **Sent Email History** | `GET /api/history` + `sent_emails.html` | **Preserve** | Add server-side pagination and search/date filters. |
| **Analytics Dashboard** | `GET /api/analytics` (aggregates all rows in Python!) | **Improve** | Replace Python in-memory aggregation with SQL `GROUP BY` queries; add reply funnel & company response metrics; render charts via Recharts/ECharts in React. |
| **Plans & Quotas (`FREE` / `PRO` / `OWNER`)** | `saas/plans.py` + `subscription_plans` table | **Preserve** | Keep plan structure; enforce `ai_generation_daily` and `max_templates` limits (currently unused in code) and keep plan limits DB-driven instead of hardcoded duplication. |
| **Rate Limiting** | In-memory `SlidingWindowLimiter` (`saas/security.py`) | **Replace** | Move to **Redis-backed** sliding-window limiter so limits persist across restarts and work across multiple Gunicorn/Uvicorn workers. |
| **Frontend UI (Jinja2 + vanilla JS)** | `saas/templates/*` + `saas/static/*` | **Replace** | Replace with **React + TypeScript + Vite + Tailwind CSS** SPA consuming versioned `/api/v1/*` JSON APIs. |
| **Legacy Streamlit Frontend & DB** | `app.py`, `ui/*`, `database.py`, `resume_manager.py` | **Replace** | Retire after confirming all personal data from `database/emails.db` is safely migrated. |
| **Schema Migrations** | Manual `ALTER TABLE` list in `saas/db.py` | **Replace** | Replace with **Alembic** versioned migrations. |
| **Legacy SQLite Migration Script** | `scripts/migrate_sqlite_to_postgres.py` | **Improve** | Fix mismatched column names (`sent_status`, `sent_timestamp`, `error_details`, `attempt_count`, `display_name`) and migrate `email_drafts` + `email_campaigns`. |
| **Transactional Email (`saas/mailer.py`)** | Brevo HTTPS → Resend HTTPS → SMTP | **Preserve** | Proven working on Render Free (HTTPS port 443). Enqueue sends via Celery with retry for faster auth responses. |
| **Security Headers & Audit Logging** | `SecurityHeadersMiddleware`, `AuditLog` | **Improve** | Add `Content-Security-Policy`, `CORSMiddleware` for SPA, trusted proxy handling, and avoid logging PII emails in audit details. |

---

## 5. Key Reuse Summary for React + FastAPI

**Directly reusable (~70% of backend domain logic):**
- `saas/crypto.py` (with minor `MultiFernet` upgrade)
- `saas/oauth.py`
- `saas/mailer.py`
- `saas/plans.py`
- `saas/storage.py` (add S3/R2 adapter behind same interface)
- `saas/email_utils.py` (email validation, MIME builder, Gmail sender, personalization, contact parser)
- `saas/reply_tracker.py` (sync logic, matcher, classifier — called from Celery task instead of thread)
- `saas/models.py` (minor cleanup of unused `verification_tokens` table)
- `saas/db.py` (session helpers + RLS policy pattern, minus manual DDL once Alembic is added)
- `saas/rls.sql`
