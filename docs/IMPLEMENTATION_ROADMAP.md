# IMPLEMENTATION_ROADMAP.md — HR Connect AI

> Phased roadmap to upgrade **HR Connect AI** from its current FastAPI + Jinja2 monolith to:  
> **React + TypeScript + Vite + Tailwind CSS** | **FastAPI** | **PostgreSQL (Alembic + RLS)** | **Redis + Celery** | **Gmail API + OAuth 2.0** | **Gemini API**.  
> **Status:** Planning only — awaiting explicit user approval before any code changes.

---

## Phase 0 — Hardening & Safety Nets *(Est. 1–2 days)*
- Take verified `pg_dump` backup of Render PostgreSQL `hr-connect-db` and confirm permanent DB plan before 30-day Free expiry.
- Fix column mismatches in `scripts/migrate_sqlite_to_postgres.py` (with `--dry-run`) and verify owner legacy data (`145` contacts, `88` history rows) is safely backed up / migrated.
- Fix quick security wins: move `GEMINI_API_KEY` to `x-goog-api-key` header, URL-encode OAuth redirect errors, configure structured logging, add `pip-compile` / `uv.lock` lockfile, add `pytest` + `pip-audit` GitHub Actions CI.

## Phase 1 — Backend Modularization & Alembic Foundation *(Est. 3–4 days)*
- Split `saas/routes/api.py` (1,525 lines) into clean domain routers (`auth`, `account`, `gmail`, `contacts`, `companies`, `resumes`, `templates`, `drafts`, `approvals`, `campaigns`, `replies`, `analytics`, `jobs`) + `services/` + `schemas/` (Pydantic v2).
- Introduce **Alembic** (`0001` baseline matching existing prod schema via `alembic stamp head`, `0002` adding `background_jobs`, indexes, and `CHECK` constraints).
- Convert auth routes to pure JSON `/api/v1/auth/*` endpoints (keep `GET /api/v1/auth/google/login` and `/integrations/gmail/connect` redirects).
- Add missing endpoints: `GET /api/v1/auth/me`, `GET /api/v1/auth/csrf`, `POST /api/v1/send/test`, `GET/POST/DELETE /api/v1/templates`, `GET/POST /api/v1/companies`, `GET /api/v1/account/sessions`, `GET /api/v1/jobs/{job_id}`.
- Add `CORSMiddleware` driven by `ALLOWED_ORIGINS` + strict CSP header.
- Replace in-memory Python analytics aggregation with SQL `GROUP BY` queries.
- Fix `POST /verify-email` flow (prevent GET prefetch consuming token) and `signup` enumeration message.

## Phase 2 — Redis + Celery Background Processing *(Est. 3–4 days)*
- Provision **Redis** (e.g., Upstash Redis / Render Key Value / Docker Compose locally).
- Replace in-memory `SlidingWindowLimiter` with Redis-backed rate limiter.
- Create Celery app (`app/worker/celery_app.py`) + Beat scheduler:
  - `send_campaign_task` — async per-contact sending enforcing `batch_send_limit`, `send_delay_seconds`, pause/resume/cancel Redis flag, short DB transactions per email, exponential backoff, quota stop, and live `background_jobs` progress.
  - `generate_personalized_drafts_task` — async company-wise Gemini / deterministic generation with `ai_generation_daily` quota enforcement.
  - `sync_user_replies_task` & `sync_all_users_beat_task` — **replaces in-process daemon thread** in `saas/main.py`.
  - `import_contacts_task` — async CSV/Excel/PDF import with row/memory caps.
  - `send_transactional_email_task` — async Brevo/Resend/SMTP auth emails with retries.
- Add `docker-compose.yml` running `api`, `worker`, `beat`, `postgres`, `redis`, and `frontend` locally in one command.

## Phase 3 — Private Object Storage & Database Security *(Est. 2–3 days)*
- Add storage abstraction (`StorageBackend` protocol) supporting `PostgresEncStorage` (fallback) and **`S3EncryptedStorage`** (Cloudflare R2 / AWS S3 / Supabase Storage).
- Backfill existing `resume_files.encrypted_content` rows with SHA-256 verification.
- Upgrade `SecretBox` to `MultiFernet` for zero-downtime encryption key rotation.
- Split PostgreSQL roles: `hr_migrator` (Alembic DDL) vs restricted `hr_app` (runtime DML + strict RLS).
- Upgrade Python runtime from `3.11.9` to `3.12`.

## Phase 4 — React + TypeScript + Vite + Tailwind Frontend *(Est. 6–10 days)*
- Scaffold `frontend/` with **React 18/19 + TypeScript + Vite + Tailwind CSS + React Router + TanStack Query + Lucide icons + Recharts**.
- Auto-generate API types from FastAPI `/openapi.json` (`openapi-typescript`).
- Build responsive, accessible UI matching existing dark-teal (`#003B3B`) + purple (`#5638F5`) + `#F6F7FC` brand system:
  - Public: Landing, Sign Up, Login, Verify Email (`POST`), Resend Verification, Forgot/Reset Password
  - Authenticated App Shell: Desktop top nav + mobile slide-in drawer + global search + unread reply & pending approval badges
  - Pages:
    1. Dashboard (KPIs, reply alerts, quick actions, mini charts)
    2. HR Contacts & Companies (paginated table + mobile cards, CSV/Excel/PDF import wizard, bulk delete/resume assign)
    3. Resume Library (drag/drop upload, inline PDF viewer, replace, set default)
    4. AI Generator (batch unique draft generation with live job progress bar)
    5. Email Composer (per-contact editor + optional master template manager)
    6. **Email Approvals** (`/approvals` — dedicated non-destructive review/edit/approve-all-unique workflow)
    7. Send Center (**Test Email Gate**, live campaign progress bar, pause/resume/cancel, retry failed)
    8. Sent Emails History (paginated, search, exact body modal)
    9. HR Replies Inbox (category tabs, AI summary, sandboxed iframe HTML/text view, original sent comparison, Open in Gmail, Sync Now)
    10. Analytics (Recharts time series, reply funnel, company response rates)
    11. Gmail Connection & Sync Settings
    12. Profile, Plan Usage & Account Security (active sessions, password change)

## Phase 5 — Verification, Cutover & Legacy Cleanup *(Est. 2–3 days)*
- Run full test matrix:
  - Backend `pytest` (unit + integration + Postgres RLS cross-user isolation + Celery eager mode tests)
  - Frontend `vitest` + **Playwright E2E** (mobile `360×800`, tablet `768×1024`, desktop `1440×900`)
  - Security checks (`pip-audit`, `npm audit`, CSP check, CSRF check)
- Deploy to staging first → verify real Google OAuth, test email, batch pause/resume, reply sync, PDF preview.
- Cut over production DNS / Render services (Web API + Celery Worker + Celery Beat + Redis + Managed PostgreSQL + Static Frontend on Vercel/Cloudflare Pages/Render Static).
- Remove legacy Streamlit files (`app.py`, `ui/`, `database.py`, `gmail_auth.py`, `email_sender.py`, `resume_manager.py`, `.streamlit/`) and Jinja templates once React SPA is verified in production.
- Submit Google OAuth app verification (`gmail.send` + `gmail.readonly`) before opening public signup beyond 100 test users.

---

## Target Folder Structure

```text
HR-Email-Automation/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── 0001_initial_schema.py
│   │   │   └── 0002_background_jobs_and_indexes.py
│   │   └── env.py
│   ├── alembic.ini
│   ├── app/
│   │   ├── main.py                  # FastAPI entry point, CORS, CSP, /livez, /readyz
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic Settings (env validation)
│   │   │   ├── crypto.py            # Argon2id, MultiFernet, signed tokens
│   │   │   ├── security.py          # Cookie auth, double-submit CSRF, Redis rate limiter
│   │   │   ├── logging.py           # Structured JSON logging
│   │   │   └── database.py          # SQLAlchemy engine, RLS tenant_session / system_session
│   │   ├── models/                  # Domain-split SQLAlchemy models
│   │   │   ├── user.py
│   │   │   ├── contact.py
│   │   │   ├── email.py
│   │   │   ├── reply.py
│   │   │   ├── billing.py
│   │   │   └── job.py
│   │   ├── schemas/                 # Pydantic v2 request/response schemas
│   │   ├── api/v1/
│   │   │   ├── router.py
│   │   │   ├── auth.py
│   │   │   ├── account.py
│   │   │   ├── gmail.py
│   │   │   ├── contacts.py
│   │   │   ├── companies.py
│   │   │   ├── resumes.py
│   │   │   ├── templates.py
│   │   │   ├── drafts.py
│   │   │   ├── approvals.py
│   │   │   ├── campaigns.py
│   │   │   ├── replies.py
│   │   │   ├── analytics.py
│   │   │   └── jobs.py
│   │   ├── services/                # Pure business logic (reused from saas/)
│   │   │   ├── oauth_service.py     # From saas/oauth.py
│   │   │   ├── mailer_service.py    # From saas/mailer.py
│   │   │   ├── storage_service.py   # S3/R2 + encrypted fallback
│   │   │   ├── ai_service.py        # Gemini 2.0 Flash (x-goog-api-key) + deterministic fallback
│   │   │   ├── email_service.py     # MIME builder + Gmail sender (from saas/email_utils.py)
│   │   │   ├── import_service.py    # CSV/Excel/PDF parser + CSV export sanitizer
│   │   │   └── reply_service.py     # From saas/reply_tracker.py
│   │   └── worker/
│   │       ├── celery_app.py        # Redis broker/backend + Beat schedule
│   │       └── tasks.py             # send_campaign, sync_replies, generate_drafts, import_contacts, auth_emails
│   ├── scripts/
│   │   ├── migrate_sqlite_to_postgres.py
│   │   └── backfill_resumes_to_s3.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_auth.py
│   │   ├── test_contacts_and_imports.py
│   │   ├── test_approvals_and_generation.py
│   │   ├── test_campaigns_celery.py
│   │   ├── test_reply_tracking.py
│   │   └── test_security_rls.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements.lock
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── e2e/                         # Playwright desktop + mobile tests
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/
│       │   ├── client.ts            # Fetch wrapper (credentials + CSRF header)
│       │   └── schema.d.ts          # Auto-generated from FastAPI OpenAPI
│       ├── components/
│       │   ├── layout/              # Navbar, MobileDrawer, Footer, AuthGuard
│       │   ├── ui/                  # Button, Card, Modal, Pill, Table, EmptyState, Toast
│       │   └── email/               # SandboxedEmailPreview, ResumeBadge
│       ├── features/
│       │   ├── auth/
│       │   ├── dashboard/
│       │   ├── contacts/
│       │   ├── resumes/
│       │   ├── generator/
│       │   ├── composer/
│       │   ├── approvals/
│       │   ├── send-center/
│       │   ├── history/
│       │   ├── replies/
│       │   ├── analytics/
│       │   ├── gmail/
│       │   └── settings/
│       └── hooks/
├── docs/
│   ├── PROJECT_AUDIT.md
│   ├── CURRENT_ARCHITECTURE.md
│   ├── API_MIGRATION_PLAN.md
│   ├── DATABASE_MIGRATION_PLAN.md
│   ├── SECURITY_AUDIT.md
│   └── IMPLEMENTATION_ROADMAP.md
├── docker-compose.yml               # api + worker + beat + postgres + redis + frontend
├── .env.example
├── .gitignore
└── README.md
```

---

## Decision Gate (Waiting for User Approval)

Before writing any migration code, please confirm:
1. **PostgreSQL host:** Stay on Render (Starter+ to avoid 30-day expiry) or move to Neon / Supabase?
2. **Redis host:** Render Key Value or Upstash Redis?
3. **PDF Object Storage:** Cloudflare R2 (zero egress) or AWS S3 / Supabase Storage?
4. **Frontend hosting:** Vercel / Cloudflare Pages (recommended for Vite static builds) or Render Static Site?
5. **Legacy Streamlit cleanup:** Archive to a Git branch/tag or keep locally untouched?
6. **Approve starting Phase 0 & Phase 1?**
