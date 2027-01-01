# PRODUCTION_READINESS_REPORT.md — HR Connect AI

> Readiness assessment for the React + TypeScript + FastAPI migration (**local build complete; NOT yet deployed to Render**).

## 1. Test & Build Results
- **Frontend production build (`npm run typecheck && npm run build`):** **PASS** (0 errors, `23.02s`).
- **Backend regression & verification tests (`pytest -v tests/test_email_verification.py tests/test_spa_api.py tests/test_saas.py`):** **8/8 PASS** (`31.50s`).
  - Covers OTP lifecycle (hashed storage, 15-min expiry, single-use, 60s resend cooldown, 5-attempt lock, honest `accepted_brevo` vs `failed_not_configured` status, anti-enumeration), SPA APIs, and legacy Jinja `/dashboard` coexistence.
- **Live Brevo inbox delivery (controlled account):** **NOT TESTED locally** — `BREVO_API_KEY` and verified `SMTP_FROM_EMAIL` are not configured in local `.env`. See [FUNCTIONAL_QA_REPORT.md](FUNCTIONAL_QA_REPORT.md) for root causes & acceptance vs delivery distinction.
- **Responsive browser QA (`/login`, `/signup`):** **PASS** at `320×568`, `360×800`, `768×1024`, and `1366×768` (zero horizontal overflow, zero clipping, zero console errors).

## 2. How to Run Locally (Two Terminals)

**Terminal 1 — FastAPI Backend**
```powershell
cd "C:\Users\VIKASH YADAV\Desktop\HR-Email-Automation"
uvicorn saas.main:app --reload --port 8000
```

**Terminal 2 — React + Vite Frontend**
```powershell
cd "C:\Users\VIKASH YADAV\Desktop\HR-Email-Automation\frontend"
npm install
npm run dev
```
Open **`http://localhost:5173`** (Vite automatically proxies `/api`, `/auth/google`, and `/integrations/gmail` to `127.0.0.1:8000`, so cookies, CSRF, and OAuth work on the same origin).

## 3. Recommended Deployment Options (Awaiting Approval)
- **Option A (Simplest, Same-Origin — Recommended):** Build `frontend/dist` during Render build (`cd frontend && npm ci && npm run build`) and serve the SPA fallback from FastAPI on `https://hr-connect-ai.onrender.com` (zero cookie/CORS/OAuth redirect changes!).
- **Option B (Split Hosting):** Host `frontend/dist` on Vercel / Cloudflare Pages and FastAPI on Render. Requires adding `ALLOWED_ORIGINS`, `FRONTEND_URL` post-OAuth redirects, and `SameSite=None; Secure` cookies (or reverse-proxying `/api` and `/auth` through the frontend domain).

## 4. Known Issues & Pre-Launch Checklist
1. **Do NOT delete legacy Jinja templates** until full authenticated regression testing passes against live PostgreSQL + Gmail OAuth.
2. **Backend gaps still pending (unchanged existing behavior):**
   - `send_batch()` runs synchronously and does not yet enforce `batch_send_limit` or `send_delay_seconds`.
   - No `POST /api/send/test` endpoint in `saas/`.
   - No AI draft improvement / AI reply suggestions endpoints yet.
   - No unified per-contact conversation timeline endpoint yet.
3. **Production infrastructure reminders:**
   - Render Free PostgreSQL (`hr-connect-db`) expires after **30 days**.
   - Google OAuth app is in **Testing** mode (`100` test users, **7-day** refresh token expiry) until published & verified.
   - `GEMINI_API_KEY` is optional; deterministic templates run when unset.
   - Reconnect Gmail once to grant all 3 scopes (`gmail.send`, `gmail.compose`, `gmail.readonly`).
4. **Minor React polish items before cutover:**
   - Add inline file-replace button in `Resumes.tsx` (`resumesService.replace` already wired).
   - Add collapsible Gmail Sync History table in `Settings.tsx` (`authService.syncHistory` already wired).
   - Check `/api/spa/auth/login` edge case: ensure `Content-Length` matches updated JSON body (already set cleanly in `spa_api.py:216`).
   - Run full authenticated Playwright E2E pass across all 13 pages on mobile + desktop.
