# SECURITY_AUDIT.md — HR Connect AI

> Read-only security assessment of `HR-Email-Automation` (`main` @ `02dd17f`).  
> **Secret Handling:** No secret values from `.env`, `credentials.json`, or `token.json` were read, printed, or included in this report.

---

## 1. What Is Already Strong (Preserve!)

- **Zero secrets committed to Git:** Verified `.env`, `credentials.json`, `token.json`, `database/emails.db`, and `contacts/hr_contacts.csv` are all gitignored and untracked.
- **No hardcoded production API keys or passwords:** Secret scan across all `.py` files found zero `AIza*`, `GOCSPX-*`, `xkeysib-*`, or `sk-*` keys.
- **Strong password hashing:** Argon2id (`time_cost=2`, `memory_cost=65536`, `parallelism=2`) in `saas/crypto.py`.
- **Single-use hashed auth tokens:** Verification & password-reset tokens stored strictly as SHA-256 hashes with expiry and `used_at` tracking.
- **Encrypted sensitive data at rest:** Google OAuth access/refresh tokens and private resume PDFs are Fernet-encrypted (`AES-128-CBC + HMAC-SHA256`) before DB storage.
- **Strict per-user Gmail & data isolation:** `user_id` on every table + PostgreSQL `FORCE ROW LEVEL SECURITY` + server-side session resolution (`resolve_authenticated_user()` never trusts frontend `user_id`).
- **Secure session cookies:** `HttpOnly=True`, `Secure=True` (in prod), `SameSite=Lax`, SHA-256 hashed in `user_sessions`, revocable per device, revoked globally on password change.
- **Double-submit CSRF protection** using constant-time `hmac.compare_digest`.
- **Safe HTML escaping & upload validation:** `body_to_safe_html()` calls `html.escape()` first; `validate_pdf_bytes()` enforces `%PDF-` magic bytes, 20 MB cap, and filename sanitization.
- **No CC/BCC mass sending:** MIME builder sends strictly one email per recipient.
- **OAuth state protection:** HMAC-signed `itsdangerous` token + HTTP-only nonce cookie + `user_id` binding for Gmail Connect.
- **Production fail-closed startup:** `saas/config.py` raises `RuntimeError` if `SECRET_KEY` or `TOKEN_ENCRYPTION_KEY` is missing in production.

---

## 2. Findings & Remediation Table

| ID | Severity | Location | Finding | Impact | Recommended Fix |
|---|---|---|---|---|---|
| **SEC-01** | **HIGH** | `saas/routes/api.py:1021` | Synchronous `POST /api/send/batch` holds DB transaction + connection open during external Gmail API calls and retries | Connection pool exhaustion (`pool_size=5`), DoS of worker threads, HTTP timeouts, no enforced `send_delay_seconds` | Move sending to **Celery workers**; acquire short DB transactions per email send, release during Gmail HTTP call. |
| **SEC-02** | **HIGH** | `saas/security.py:48`, `render.yaml:16`, `Procfile:1` | `X-Forwarded-For` takes first IP blindly with `--forwarded-allow-ips='*'` | Clients can spoof IP headers to bypass rate limits if not strictly overwritten by edge proxy | Restrict `--forwarded-allow-ips` to trusted proxy CIDRs and read the rightmost untrusted proxy hop. |
| **SEC-03** | **HIGH** | `saas/security.py:23` | In-memory `SlidingWindowLimiter` | Rate limits vanish on restart and do not coordinate across multiple workers/replicas (brute-force risk on login/signup/AI) | Replace with **Redis-backed** rate limiter (`INCR` + `EXPIRE` or Lua sliding window). |
| **SEC-04** | **MEDIUM** | `saas/email_utils.py:202`, `saas/reply_tracker.py:151` | `GEMINI_API_KEY` passed in URL query string (`?key=...`) | API keys in URLs risk leaking into proxy logs, HTTP debug traces, or APM/exception reports | Send key in `x-goog-api-key` HTTP header instead of query parameter. |
| **SEC-05** | **MEDIUM** | `saas/db.py:130`, `saas/rls.sql` | Application connects using the **table-owner DB role** and sets `app.bypass_rls = 'on'` in `system_session()` | Any future SQL injection could toggle `app.bypass_rls='on'` and bypass RLS across all tenants | Use a separate restricted `hr_app` DB role without DDL/bypass privileges; keep `hr_migrator` only for Alembic. |
| **SEC-06** | **MEDIUM** | `saas/main.py:28` | Missing `Content-Security-Policy` (CSP) header | Reduces defense-in-depth against XSS (especially important with user-supplied email HTML previews) | Add strict CSP (`default-src 'self'`; avoid `unsafe-inline` scripts in the React build; sandbox email HTML previews in `<iframe sandbox="">`). |
| **SEC-07** | **MEDIUM** | `saas/routes/auth.py:140` | `POST /signup` reveals `"An account with this email already exists."` | Allows attackers to enumerate registered user emails | Return a generic message on signup (or email an "Account already exists" notice to the owner address). *(Note: `forgot-password` and `resend-verification` already correctly prevent enumeration!)* |
| **SEC-08** | **MEDIUM** | `saas/routes/auth.py:467, 553` | Raw exception/error text interpolated directly into `RedirectResponse` query string without `urllib.parse.quote()` | Broken redirects, parameter injection, or leaking internal error text into browser history | URL-encode error codes with `urllib.parse.quote` and map internal errors to safe fixed error codes. |
| **SEC-09** | **MEDIUM** | `saas/config.py:133-135` | Hardcoded dev fallback secret (`dev-only-insecure-secret-...`) and `TOKEN_ENCRYPTION_KEY` defaults to `SECRET_KEY` when unset outside prod | If `APP_ENV` is accidentally misconfigured, app boots with known secret; lacks cryptographic key separation | Require explicit env vars even in staging; generate ephemeral random secrets in local dev or fail with clear setup message; separate signing vs encryption keys always. |
| **SEC-10** | **MEDIUM** | `saas/crypto.py:48` | Static salt in `_derive_fernet_key()` and single `Fernet` instance (no rotation support) | Cannot rotate `TOKEN_ENCRYPTION_KEY` without breaking decryption of all existing Gmail tokens and PDFs | Switch to `cryptography.fernet.MultiFernet` with versioned key list (`TOKEN_ENCRYPTION_KEYS`) to enable zero-downtime key rotation. |
| **SEC-11** | **MEDIUM** | `saas/routes/api.py:304` | Verify CSV/Excel export formula injection hygiene | Malicious company name starting with `=cmd\|...`, `+`, `-`, or `@` executes as a formula in Excel | Prefix cell values starting with `=`, `+`, `-`, `@`, `\t`, `\r` with a single quote `'`. |
| **SEC-12** | **MEDIUM** | `saas/routes/auth.py:227` | `GET /verify-email?token=...` consumes single-use token on GET | Email security scanners (Outlook Safe Links, corporate firewalls) prefetch GET links and invalidate tokens before the user clicks | In React SPA, route `/verify-email?token=...` to a page that confirms via `POST /api/v1/auth/verify-email`. |
| **SEC-13** | **MEDIUM** | `requirements.txt` | Floating `>=` dependency versions without lockfile or hash pinning | Non-reproducible builds & supply-chain risk | Generate locked `requirements.lock` (via `pip-compile` or `uv lock`) + run `pip-audit` in CI. |
| **SEC-14** | **LOW** | `saas/routes/api.py:1438` | `POST /api/profile` saves `linkedin_url`, `github_url`, `leetcode_url` without server-side `https://` scheme validation | `javascript:` URL could be stored if later rendered as `<a href=...>` (note: `body_to_safe_html` escapes & only auto-links `https://`, so currently mitigated in HTML emails) | Validate `https://` scheme + allowed hostnames server-side in Pydantic schema. |
| **SEC-15** | **LOW** | `saas/routes/auth.py:595` | Audit log `details` stores plaintext `gmail_email` | Unnecessary PII retention in audit logs | Store redacted email or hash/domain only where feasible; define audit log retention policy. |
| **SEC-16** | **LOW** | `saas/main.py` | No structured logging / `logging.basicConfig()` | `logger.info` messages silently dropped; harder to monitor security events and sync failures | Configure JSON structured logging (no tokens/passwords/emails) + optional Sentry error tracking. |
| **SEC-17** | **LOW** | `saas/email_utils.py:423`, `resume_manager.py` | Unbounded Excel/PDF decompression during upload parsing (zip-bomb risk) | Large compressed `.xlsx` or complex PDF could spike RAM on 512 MB Free tier | Enforce max decompressed size, max rows (e.g., 5,000), max pages (e.g., 50), and parse inside Celery worker with memory limits. |
| **SEC-18** | **LOW** | Local disk | Legacy `credentials.json`, `token.json`, `.env`, and unencrypted `database/emails.db` sit on local machine | Local theft exposure (not exposed via Git or Render) | Archive/delete `credentials.json` and `token.json` after confirming Google Web OAuth works fully; keep encrypted backup of `emails.db`. |
| **SEC-19** | **INFO** | Google Cloud Console | OAuth app (`oauth-client-id-519510`) is in **Testing** mode | Only up to 100 manually added test users can connect Gmail; refresh tokens expire after 7 days in Testing mode! | Publish app & complete **Google OAuth verification** (required for `gmail.send` + `gmail.readonly` restricted scopes) before public launch. |

> **Important Note on SEC-19 (Google Testing Mode):** Refresh tokens issued while an OAuth app is in *Testing* mode automatically expire every **7 days** (for non-internal users). Publishing & verifying the OAuth app is mandatory before public SaaS users can rely on uninterrupted background HR reply tracking.
