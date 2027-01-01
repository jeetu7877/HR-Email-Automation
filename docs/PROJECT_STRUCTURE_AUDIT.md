# PROJECT_STRUCTURE_AUDIT.md — HR Connect AI

> **Phase 1 Read-Only Inspection** (`main` @ `c24a0af` with uncommitted `frontend/`, `saas/routes/spa_api.py`, `tests/test_spa_api.py`, and report `.md` files).  
> **Code Modifications Made:** None.

---

## 1. Three Frontend Layers Currently Present

| Directory | Stack | Status | Referenced By | Production Today? |
|---|---|---|---|---|
| **`ui/`** (14 files) + root `app.py`, `.streamlit/` | Legacy **Streamlit** single-user UI | **Obsolete** (`streamlit` not in `requirements.txt`) | **ONLY** root `app.py` | **No** |
| **`saas/templates/`** (22 HTML) + **`saas/static/`** (2 files) | **Jinja2 SSR** + vanilla JS | **Active Live Fallback** | `saas/main.py`, `saas/routes/pages.py`, `saas/routes/auth.py` | **YES** (`render.yaml`, `Procfile`) |
| **`frontend/`** (29 `src/` files) | **React 18 + TypeScript + Vite + Tailwind CSS** | **Ready (Uncommitted)** (`npm run build` passes) | Standalone Vite app calling `/api/*` & `/api/spa/*` | **No** *(local build only)* |

---

## 2. Detailed Inspection Findings

### A. Inside `ui/` (14 files — 100% Streamlit)
- `ui/__init__.py`, `ui/components.py`, `ui/theme.py` (53 KB)
- `ui/pages/__init__.py`, `analytics.py`, `composer.py`, `contacts.py`, `dashboard.py`, `preview.py`, `profile.py`, `resume_library.py`, `send_center.py`, `sent_emails.py`, `settings.py`
- **All imports:** Referenced **only** by root `app.py` (lines 14–24). Zero references from `saas/`, `scripts/`, or `tests/`.

### B. Legacy Root Python Modules (Supporting Streamlit)
- `app.py` (imports `streamlit` + `ui.*`)
- `config.py`, `database.py` (70 KB SQLite), `email_sender.py`, `gmail_auth.py` (Desktop `InstalledAppFlow`), `resume_manager.py`, `.streamlit/config.toml`
- **All imports:** Zero references from `saas/` or `scripts/`. **ONLY** imported by `tests/test_core.py` (13 legacy unit tests).

### C. Inside `frontend/` (Canonical React + TypeScript App — 29 `src/` files)
- Core: `main.tsx`, `App.tsx`, `index.css`, `vite-env.d.ts`, `types/index.ts`
- State: `context/AuthContext.tsx`, `context/ToastContext.tsx`
- Services: `services/api.ts`, `auth.service.ts`, `contacts.service.ts`, `outreach.service.ts`
- Layout & UI: `layouts/AppLayout.tsx`, `components/common/UI.tsx`
- Pages (15): `Login`, `Signup`, `AuthExtras` (Forgot/Reset/Verify), `Dashboard`, `Contacts`, `Resumes`, `Generator`, `Composer`, `Approvals`, `Campaigns`, `SentEmails`, `Replies`, `FollowUpDrafts`, `Templates`, `Analytics`, `Settings`
- All 9 runtime npm dependencies are actively used: `react`, `react-dom`, `react-router-dom`, `axios`, `@tanstack/react-query`, `lucide-react`, `recharts` (no dead deps).

### D. Active Backend (`saas/`)
- `main.py`, `config.py`, `db.py`, `models.py`, `rls.sql`, `crypto.py`, `security.py`, `oauth.py`, `storage.py`, `plans.py`, `mailer.py`, `email_utils.py`, `reply_tracker.py`, `followup_service.py`
- Routes: `routes/auth.py`, `routes/pages.py`, `routes/api.py`, **`routes/spa_api.py`** *(uncommitted additive JSON API)*
- **Must remain intact:** `saas/templates/` & `saas/static/` stay active as the production fallback until React is explicitly wired into Render and verified.

### E. Deployment, Docker & Dependencies
- **Docker:** **No `Dockerfile` or `docker-compose.yml` exists** in the repository.
- **Render (`render.yaml`):** Builds Python only (`pip install -r requirements.txt`) and runs `uvicorn saas.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`.
- **Procfile:** Same `uvicorn saas.main:app` command.
- **Python dependencies (`requirements.txt`):** `streamlit` already removed; `jinja2` still required while `saas/routes/pages.py` serves fallback SSR pages. `google-auth-oauthlib` is only used by legacy `gmail_auth.py` (removable once legacy files are archived).

### F. Root Documentation & Local Data
- **11 loose `.md` reports at root:** `API_INTEGRATION_REPORT.md`, `API_MIGRATION_PLAN.md`, `CURRENT_ARCHITECTURE.md`, `DATABASE_MIGRATION_PLAN.md`, `FEATURE_PARITY_REPORT.md`, `IMPLEMENTATION_ROADMAP.md`, `PRODUCTION_READINESS_REPORT.md`, `PROJECT_AUDIT.md`, `REACT_MIGRATION_REPORT.md`, `RESPONSIVE_TEST_REPORT.md`, `SECURITY_AUDIT.md` → move cleanly into `docs/`.
- **Local runtime/secret files (gitignored — NEVER touch/commit):** `.env`, `credentials.json`, `token.json`, `database/emails.db`, `database/saas_local.db`, `contacts/hr_contacts.csv`, `resumes/library/resume.pdf`.

### G. Feature Gap Check (`ui/` vs `frontend/`)
Every active workflow from `ui/` exists in `frontend/` **except** two items previously missing in `saas/` itself (not React bugs):
1. `Test Email Verification` button (`POST /api/send/test` is absent in `saas/` — only existed in legacy Streamlit).
2. Inline `Replace PDF` button in `Resumes.tsx` (`resumesService.replace()` is already implemented in `contacts.service.ts`!).
3. Gmail `Sync History` viewer in `Settings.tsx` (`authService.syncHistory()` is already implemented in `auth.service.ts`!).

---

## 3. Proposed Safe Cleanup Plan (Awaiting Approval)

1. **Git Safety Checkpoint:** Commit current uncommitted `frontend/` + `saas/routes/spa_api.py` + `tests/test_spa_api.py` + reports on a clean checkpoint commit (or branch) so zero work can be lost.
2. **Archive Obsolete Streamlit Code (NO blind deletion!):**
   - Move `ui/`, `app.py`, `config.py`, `database.py`, `email_sender.py`, `gmail_auth.py`, `resume_manager.py`, `.streamlit/`, and `tests/test_core.py` → **`archive/legacy_streamlit/`** *(preserving history & reference; keeps `database/emails.db` & `resumes/` completely untouched!)*.
   - Alternatively, keep `tests/test_core.py` passing if legacy files are kept — archiving them together keeps `pytest` clean on `tests/test_saas.py`, `tests/test_replies_and_personalization.py`, `tests/test_followups.py`, and `tests/test_spa_api.py`.
3. **Organize Docs & Migrations:**
   - Move all 11 audit/migration/report `.md` files (plus this file) into **`docs/`** (keep `README.md` at repo root).
   - Create **`migrations/`** containing a clear `README.md` + copy/reference symlink note pointing to `saas/rls.sql` and `saas/db.py` additive migrations (no destructive Alembic rewrite).
4. **Small Polish in Canonical `frontend/`:**
   - Wire already-built `resumesService.replace()` button in `Resumes.tsx` and `authService.syncHistory()` table in `Settings.tsx`.
   - Confirm zero duplicate components, zero unused imports, and clean `npm run build`.
5. **Preserve Production Fallback:**
   - Keep `saas/templates/`, `saas/static/`, and `jinja2` intact **until** you approve deploying `frontend/dist` to Render (so live `https://hr-connect-ai.onrender.com` never breaks!).
   - Do **not** deploy automatically.
6. **Final Verification & Reports:**
   - Run `pytest` on all active SaaS tests + `npm run build` + `npx tsc --noEmit`.
   - Deliver `docs/CLEANUP_REPORT.md`, `docs/FEATURE_PRESERVATION_REPORT.md`, and `docs/FINAL_ARCHITECTURE.md` with exact final folder tree, files moved, and run commands.
