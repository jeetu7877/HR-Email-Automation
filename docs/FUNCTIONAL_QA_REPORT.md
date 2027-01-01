# FUNCTIONAL_QA_REPORT.md — HR Connect AI

> **Date:** 2027-01-01  
> **Focus:** End-to-end Email Verification Fix & Root-Cause Investigation (local only — **not pushed/deployed**).

---

## 1. Actual Root Causes Found
1. **Local `.env` has no transactional email provider configured:** `BREVO_API_KEY`, `RESEND_API_KEY`, `SMTP_USER`, `SMTP_APP_PASSWORD`, and `SMTP_FROM_EMAIL` are all unset locally (`smtp_configured: False`). `saas/mailer.py` therefore skips sending and returns `(False, "email_provider_not_configured")`.
2. **`render.yaml` omitted Brevo/Resend/Frontend keys:** `BREVO_API_KEY`, `RESEND_API_KEY`, `SMTP_FROM_EMAIL`, and `FRONTEND_URL` were missing from `render.yaml` (making blueprint sync miss them and risking `brevo_missing_sender_email`).
3. **Vite `preview` missing proxy:** `frontend/vite.config.ts` only configured `server.proxy` (`:5173`), not `preview.proxy` (`:4173`), causing `/api/spa/*` requests from `vite preview` to return `404`.
4. **Silent UX & ambiguous acceptance reporting:** `Signup.tsx` showed a green success banner even when `email_sent` was `false`, and `saas/mailer.py` returned generic `"sent_brevo"` without capturing Brevo's `messageId` or clearly distinguishing **accepted** vs **failed** vs **not configured**.
5. **Missing OTP flow, cooldown, and attempt limiting:** Only long URL tokens existed previously — no 6-digit OTP, no server-side 60s resend cooldown, and no max incorrect attempt lockout.

## 2. Exact Fixes Applied
- **`saas/models.py` & `saas/db.py` (additive, zero destructive migration):** Added `otp_hash`, `otp_expires_at`, `failed_attempts`, `delivery_status`, and `provider_message_id` on `email_verification_tokens`.
- **`saas/mailer.py`:** Preserved Brevo HTTPS API; captures Brevo `messageId` (`accepted_brevo:<id>`) and classifies `brevo_missing_sender_email`, `brevo_auth_error_401/403`, `brevo_sender_unverified`, and network errors without logging API keys. Verification email now includes both the **6-digit OTP (15 min)** and **verification link (24h)**.
- **`saas/config.py`, `render.yaml`, `.env.example`:** Added `FRONTEND_URL` (`frontend_url`) for React verification links and declared `BREVO_API_KEY`, `RESEND_API_KEY`, `SMTP_FROM_EMAIL`, `FRONTEND_URL` in `render.yaml` (`sync: false`).
- **`saas/routes/spa_api.py`:**
  - `POST /api/spa/auth/signup`: Issues hashed link token + hashed 6-digit OTP (`secrets.randbelow`), invalidates older unused tokens, never returns/logs OTP or token, records honest `delivery_status` + `provider_message_id`.
  - `POST /api/spa/auth/verify-otp`: Constant-time check, 15-min expiry, max 5 wrong attempts (locks token on 5th miss), single-use, sends Welcome email on success.
  - `POST /api/spa/auth/resend-verification`: Server-side 60s cooldown (`429`), anti-enumeration generic response, invalidates previous unused tokens.
- **`frontend/vite.config.ts`:** Mirrored proxy into `preview.proxy` (`:4173`).
- **`frontend/src/pages/Signup.tsx`, `AuthExtras.tsx`, `services/auth.service.ts`:** Post-signup redirect to `/verify-email?email=...&status=...&cooldown=60` with 6-digit OTP input, honest warning banner when `failed_*`, Verify button, Resend button with 60s countdown, link-token auto-verify, and Return to Sign In link.

## 3. Actual Test Results (PASS / FAIL / NOT TESTED)

| Test Scenario | Status | Evidence / Notes |
|---|---|---|
| Signup without provider reports honest failure (`failed_not_configured`) | **PASS** | `tests/test_email_verification.py` |
| Signup triggers verification email & stores OTP/token strictly hashed | **PASS** | Mocked Brevo acceptance (`accepted_brevo:msg-123`); raw OTP absent from API response & DB |
| Unverified account cannot log in (`403`) | **PASS** | `tests/test_email_verification.py` |
| Resend blocked during 60s cooldown (`429`) | **PASS** | `tests/test_email_verification.py` |
| Incorrect OTP rejected (`400`) & 5th miss locks/invalidates code (`429`) | **PASS** | `tests/test_email_verification.py` |
| Expired OTP rejected (`400`) | **PASS** | `tests/test_email_verification.py` |
| Resend works after cooldown & issues fresh OTP | **PASS** | `tests/test_email_verification.py` |
| Correct OTP verifies account & triggers Welcome email | **PASS** | `tests/test_email_verification.py` |
| Reused OTP rejected (`400`) | **PASS** | `tests/test_email_verification.py` |
| Verified account can log in (`200`) | **PASS** | `tests/test_email_verification.py` |
| Anti-enumeration on unknown email resend | **PASS** | Generic `200` message returned |
| Magic verification link email subject (`Verify Your HR Connect AI Account`), **Verify Email Address** button + fallback URL | **PASS** | `test_magic_verification_link_lifecycle_and_prod_url_guard` |
| Magic verification link valid token verifies account (30-min expiry), unverified blocked (`403`/`401`), verified logs in (`200`) | **PASS** | `test_magic_verification_link_lifecycle_and_prod_url_guard` |
| Magic verification link rejects invalid/tampered, reused, and expired (`>30m`) tokens | **PASS** | `test_magic_verification_link_lifecycle_and_prod_url_guard` |
| Production `FRONTEND_URL` guard refuses `localhost`/`127.0.0.1` fallback in prod | **PASS** | Falls back to `APP_BASE_URL` / `RENDER_EXTERNAL_URL` |
| Existing SaaS + SPA regression suite (`test_saas.py`, `test_spa_api.py`) | **PASS** | `8/8 passed` earlier + `4/4 passed in 7.13s` on latest run |
| React typecheck + production build (`npm run typecheck && npm run build`) | **PASS** | `0 errors, 23.02s` |
| **Real Brevo inbox delivery to a live controlled email account** | **FAIL (External Config Blocker)** | Tested live after user added `BREVO_API_KEY` & `SMTP_FROM_EMAIL` to local `.env`. Brevo API returned **HTTP 401 (`brevo_auth_error_401`)**: `"We have detected you are using an unrecognised IP address 157.48.236.105."` — fix by adding the IP or disabling IP restriction at `https://app.brevo.com/security/authorised_ips`, then retry resend. |
| **Remote Render verification email delivery** | **NOT TESTED** | Changes not pushed/deployed per strict instructions. |
