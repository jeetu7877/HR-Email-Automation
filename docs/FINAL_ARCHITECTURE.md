# FINAL_ARCHITECTURE.md — HR Connect AI

> Clean, canonical repository architecture after archiving legacy Streamlit code and organizing docs & migrations.

## 1. Final Folder Tree

```text
HR-Email-Automation/
├── frontend/                     # ONLY active frontend (React 18 + TypeScript + Vite + Tailwind)
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts            # Dev proxy -> http://127.0.0.1:8000
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   ├── tsconfig.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx               # Lazy-loaded routes + AuthGuard
│       ├── index.css
│       ├── types/index.ts
│       ├── context/              # AuthContext, ToastContext
│       ├── layouts/AppLayout.tsx # Collapsible dark-navy sidebar + mobile drawer
│       ├── components/common/UI.tsx
│       ├── services/             # api.ts, auth.service.ts, contacts.service.ts, outreach.service.ts
│       └── pages/                # 15 API-connected pages (zero mock data)
├── saas/                         # Existing FastAPI multi-tenant backend (preserved intact)
│   ├── main.py                   # App factory, CORS, security headers, reply sync + daily follow-up jobs
│   ├── config.py
│   ├── db.py                     # SQLAlchemy 2.0, RLS, additive startup migrations
│   ├── models.py                 # 23 ORM models
│   ├── rls.sql                   # PostgreSQL FORCE ROW LEVEL SECURITY reference SQL
│   ├── crypto.py                 # Argon2id, Fernet, signed tokens
│   ├── security.py               # HTTP-only sessions, double-submit CSRF, rate limiter, audit logs
│   ├── oauth.py                  # Google Web OAuth 2.0 + token refresh
│   ├── storage.py                # Private Fernet-encrypted PDF validation & storage
│   ├── plans.py                  # FREE / PRO / OWNER quotas
│   ├── mailer.py                 # Brevo / Resend HTTPS API + SMTP fallback
│   ├── email_utils.py            # Drafting, Gemini AI, MIME (no CC/BCC), Gmail send, contact parser
│   ├── reply_tracker.py          # Inbox sync, header/thread matching, AI classification
│   ├── followup_service.py       # Follow-up eligibility, Gemini AI, Gmail Drafts API, auto-cancel
│   ├── routes/
│   │   ├── api.py                # Existing REST endpoints
│   │   ├── auth.py               # Existing SSR auth + Google OAuth callbacks
│   │   ├── pages.py              # Preserved Jinja SSR fallback (live on Render until cutover)
│   │   └── spa_api.py            # Additive JSON APIs for React SPA
│   ├── templates/                # Preserved live production fallback until React cutover
│   └── static/                   # Preserved live production fallback until React cutover
├── tests/                        # Active SaaS test suite (11/11 passing)
│   ├── test_saas.py
│   ├── test_replies_and_personalization.py
│   ├── test_followups.py
│   └── test_spa_api.py
├── scripts/
│   └── migrate_sqlite_to_postgres.py
├── migrations/
│   └── README.md                 # Documents saas/db.py + saas/rls.sql migration setup
├── docs/                         # All 15 architecture, audit, migration & QA reports
├── archive/
│   └── legacy_streamlit/         # Archived ui/, app.py, legacy SQLite modules, .streamlit/, test_core.py
├── contacts/                     # Local gitignored contact templates/data
├── database/                     # Local gitignored SQLite files (preserved untouched)
├── resumes/                      # Local gitignored resume PDFs (preserved untouched)
├── render.yaml
├── Procfile
├── requirements.txt              # Cleaned (google-auth-oauthlib removed)
├── requirements-dev.txt
├── .env.example
├── .gitignore
└── README.md
```

## 2. Commands to Run Locally

```powershell
# Backend (FastAPI)
cd "C:\Users\VIKASH YADAV\Desktop\HR-Email-Automation"
uvicorn saas.main:app --reload --port 8000

# Frontend (React + Vite)
cd "C:\Users\VIKASH YADAV\Desktop\HR-Email-Automation\frontend"
npm run dev
```
Open **`http://localhost:5173`** (Vite proxies `/api`, `/auth/google`, and `/integrations/gmail` cleanly to `127.0.0.1:8000`).

### Run Active Tests & Build
```powershell
# Backend tests
python -m pytest -v tests/test_saas.py tests/test_replies_and_personalization.py tests/test_followups.py tests/test_spa_api.py

# Frontend typecheck & production build
cd frontend && npm run typecheck && npm run build
```

## 3. Remaining Decisions Before Production Deployment
1. Approve pushing the cleaned architecture to GitHub (`main`).
2. Choose hosting strategy for `frontend/dist/`: same-origin served from FastAPI on Render (recommended — zero CORS/OAuth changes) vs split Vercel/Cloudflare Pages.
3. Run a quick authenticated live check of Gmail OAuth, 1 test send, HR reply sync, and follow-up draft creation before retiring `saas/templates/` and `saas/static/`.
