# HR Connect AI — Multi-Tenant SaaS Platform

**Smart HR Outreach. Personalized Career Opportunities.**

Production-ready multi-user SaaS built with **FastAPI + PostgreSQL (Row Level Security) + SQLAlchemy 2.0 + Argon2id + Fernet Encryption + Google Web OAuth 2.0**.

Anyone can register an independent account, connect **their own Gmail**, manage **their own private HR contacts & encrypted PDF resumes**, approve personalized emails, and track **only their own outreach history**.

## Architecture

- **Backend:** FastAPI (`saas/main.py`) with HTTP-only `Secure` `SameSite=Lax` cookie sessions, double-submit CSRF tokens, sliding-window rate limiting, audit logging, and security headers.
- **Multi-Tenant Database:** PostgreSQL with `user_id` on every tenant table and enforced **PostgreSQL Row Level Security (`FORCE ROW LEVEL SECURITY`)** via `app.current_user_id`.
- **Private Encrypted Storage:** Resume PDFs are validated (`%PDF-` header, max 20 MB), Fernet-encrypted at rest, stored privately in PostgreSQL `BYTEA`, and served only via authenticated `/api/resumes/{id}/download` & `/preview` endpoints (never public URLs).
- **Per-User Gmail OAuth 2.0:** Cloud-compatible Web OAuth callback (`/integrations/gmail/connect` → `/integrations/gmail/callback`) with HMAC-signed `state` validation and Fernet-encrypted refresh tokens at rest. Zero sharing of platform owner credentials.
- **Auth & Transactional Email:** Argon2id password hashing, Google Sign-In (`/auth/google/login`), email verification, forgot/reset password, and dedicated platform Gmail SMTP (`SMTP_HOST`, `SMTP_USER`, `SMTP_APP_PASSWORD`).
- **Plans & Quotas:** Ready-to-scale `FREE` (50 contacts, 20 emails/day, 3 resumes) and `PRO` (5,000 contacts, 250 emails/day, 50 resumes) plan architecture (billing not enabled yet).
- **Permanent Duplicate Prevention:** Partial unique index `idx_unique_live_sent_per_user` on `(user_id, normalized_email)` prevents duplicate sends per user while allowing different users to contact the same company independently.

## Required Environment Variables (Render)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Render PostgreSQL connection string (`hr-connect-db`) |
| `APP_ENV` | `production` |
| `COOKIE_SECURE` | `true` |
| `SECRET_KEY` | Random secret for signed OAuth states & sessions |
| `TOKEN_ENCRYPTION_KEY` | Fernet encryption key for OAuth tokens & private PDFs |
| `GOOGLE_CLIENT_ID` | Google Cloud OAuth 2.0 **Web Application** Client ID |
| `GOOGLE_CLIENT_SECRET` | Google Cloud OAuth 2.0 **Web Application** Client Secret |
| `SMTP_HOST` / `SMTP_PORT` | Dedicated platform SMTP (`smtp.gmail.com` / `587`) |
| `SMTP_USER` / `SMTP_APP_PASSWORD` | Platform Gmail address + App Password for verification/reset emails |
| `GEMINI_API_KEY` | *(Optional)* Gemini API key for company-wise AI email generation & HR reply classification |
| `ENABLE_BACKGROUND_SYNC` | *(Optional)* `true` to poll connected Gmail inboxes for HR replies |
| `SYNC_INTERVAL_SECONDS` | *(Optional)* Background reply polling interval (default `300`) |
| `OWNER_EMAIL` | *(Optional)* Owner account email assigned unlimited `owner` plan |

### New Features
- **HR Email Reply Tracking (`/replies`):** Syncs real incoming replies via Gmail API (`gmail.readonly` + `gmail.send`), matches by `threadId` → `In-Reply-To` → `References` → sender email, updates contact status to `HR Replied`, classifies replies (`Interested`, `Interview Scheduled`, `Resume Requested`, `Rejected`, `Other`) with short summary, auto-marks Read on open, deduplicates permanently (`UNIQUE (user_id, gmail_message_id)`), records sync history, and polls continuously in the background (persisted in PostgreSQL across restarts). Never fabricates replies or auto-replies.
- **Company-Wise Personalized Email Generator (`/generator`):** Uses company name, website, job role, job description, user skills, projects, and real PDF resume text to generate unique English subject + body per HR contact with preview table, editing, regeneration, manual approval gate, and `threadId` / `Message-ID` persistence on send.

### Google Cloud Console Redirect URIs (Web Application Client)
Add BOTH authorized redirect URIs:
- `https://hr-connect-ai.onrender.com/auth/google/callback`
- `https://hr-connect-ai.onrender.com/integrations/gmail/callback`

## Migrating Existing Local SQLite Data to Owner Account

The original local `database/emails.db` is **never modified or deleted**. Once PostgreSQL `DATABASE_URL` and `TOKEN_ENCRYPTION_KEY` are set, run:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --owner-email your-email@gmail.com \
  --owner-password "YourStrongPassword!"
```

Re-running the script is safe and idempotent. Migrated records belong strictly to the owner account and are completely invisible to newly registered users.

## Running Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v tests/test_saas.py tests/test_core.py
```

*(Legacy single-user Streamlit app files remain preserved in the repository for local reference.)*
