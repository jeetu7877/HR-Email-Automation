# API_MIGRATION_PLAN.md — HR Connect AI

> Plan for migrating the current hybrid SSR + `/api/*` endpoints to a clean, versioned, JSON-only **`/api/v1/*`** contract for **React + TypeScript + Vite + Tailwind CSS**.

---

## 1. Key Contract Changes Needed

1. **Remove HTML-returning routes from FastAPI** (`saas/routes/pages.py` and HTML responses in `saas/routes/auth.py`). React Router handles all client routes (`/dashboard`, `/contacts`, `/approvals`, `/replies`, etc.).
2. **Convert Auth endpoints from `303 RedirectResponse` forms to JSON REST APIs** returning proper HTTP status codes (`200`, `201`, `400`, `401`, `403`, `409`, `429`) and consistent error shape:
   ```json
   { "error": { "code": "EMAIL_NOT_VERIFIED", "message": "Please verify your email first." } }
   ```
3. **Add `CORSMiddleware`** configured via `ALLOWED_ORIGINS` (e.g., `http://localhost:5173` in dev, production frontend domain in prod) with `allow_credentials=True` so HTTP-only session cookies work seamlessly.
4. **Standardize pagination** on list endpoints (`?page=1&page_size=25&q=...&sort=...`) returning `{ "items": [...], "total": 145, "page": 1, "page_size": 25 }`.
5. **Convert long-running operations to async `202 Accepted` job endpoints** backed by **Celery + Redis** with `GET /api/v1/jobs/{job_id}` polling (or optional SSE stream).
6. **Generate typed TypeScript client** directly from FastAPI OpenAPI schema (`openapi-typescript` + TanStack Query).

---

## 2. Complete Endpoint Mapping (Current → `/api/v1/*`)

### Auth & Account
| Current Route | Target `/api/v1` Endpoint | Disposition | Notes |
|---|---|---|---|
| `POST /signup` (Form + 303) | `POST /api/v1/auth/signup` | **Replace** | JSON body; generic response when possible or clear `409` decision; returns `{ "ok": true, "email_sent": true }`. |
| `POST /login` (Form + 303) | `POST /api/v1/auth/login` | **Replace** | JSON body; sets HTTP-only session + CSRF cookies; returns user + profile + plan summary. |
| `GET /verify-email?token=` (HTML) | `POST /api/v1/auth/verify-email` | **Replace** | React `/verify-email` page reads `?token=` and POSTs JSON `{ "token": "..." }` (prevents link-scanner pre-fetching from consuming single-use tokens!). |
| `POST /resend-verification` (Form) | `POST /api/v1/auth/resend-verification` | **Improve** | JSON body; keep generic anti-enumeration message + Redis rate limit. |
| `POST /forgot-password` (Form) | `POST /api/v1/auth/forgot-password` | **Improve** | JSON body; generic anti-enumeration message + Redis rate limit. |
| `POST /reset-password` (Form) | `POST /api/v1/auth/reset-password` | **Replace** | JSON body `{ "token", "new_password" }`; revokes all other sessions. |
| `POST /logout` (Form + 303) | `POST /api/v1/auth/logout` | **Replace** | JSON `200`; revokes session + clears cookie. |
| *(missing)* | `GET /api/v1/auth/me` | **Add** | Bootstrap endpoint for React app (returns user, profile, plan, usage, Gmail status, unread replies, pending approvals). |
| *(missing)* | `GET /api/v1/auth/csrf` | **Add** | Ensures CSRF cookie is issued for SPA before first mutation. |
| `GET /auth/google/login` | `GET /api/v1/auth/google/login` | **Preserve** | Browser top-level redirect to Google OAuth. |
| `GET /auth/google/callback` | `GET /api/v1/auth/google/callback` | **Improve** | Redirects to `${FRONTEND_URL}/dashboard` or `${FRONTEND_URL}/login?error=...` (URL-encoded!). |
| `POST /api/account/password` | `POST /api/v1/account/password` | **Preserve** | Same logic; keep revoking other sessions. |
| *(missing)* | `GET /api/v1/account/sessions` | **Add** | Lists active sessions (currently only SSR in `pages.py`). |
| `DELETE /api/account/sessions/{id}` | `DELETE /api/v1/account/sessions/{id}` | **Preserve** | Revoke single session. |

### Gmail Integration & Sync
| Current Route | Target `/api/v1` Endpoint | Disposition | Notes |
|---|---|---|---|
| `GET /integrations/gmail/connect` | `GET /api/v1/integrations/gmail/connect` | **Preserve** | Accepts optional `?email=` (`login_hint`). |
| `GET /integrations/gmail/callback` | `GET /api/v1/integrations/gmail/callback` | **Improve** | Redirects to `${FRONTEND_URL}/gmail?msg=...` or `?error=...` (with `urllib.parse.quote`). |
| `POST /api/gmail/disconnect` | `POST /api/v1/integrations/gmail/disconnect` | **Preserve** | Revokes token at Google + deletes row. |
| *(missing)* | `GET /api/v1/integrations/gmail/status` | **Add** | Dedicated JSON status endpoint (connected email, scopes, sync status, last error). |
| `POST /api/gmail/sync-settings` | `PATCH /api/v1/integrations/gmail/sync-settings` | **Preserve** | Toggle `sync_enabled`. |
| `POST /api/replies/sync` | `POST /api/v1/replies/sync` | **Improve** | Enqueues Celery sync task (`202 { "job_id": "..." }`) instead of blocking HTTP worker. |
| `GET /api/sync/history` | `GET /api/v1/sync/history` | **Preserve** | Add pagination. |

### Contacts, Companies & Resumes
| Current Route | Target `/api/v1` Endpoint | Disposition | Notes |
|---|---|---|---|
| `GET /api/contacts` | `GET /api/v1/contacts` | **Improve** | Add server-side pagination + status/company/search filters. |
| `POST /api/contacts` | `POST /api/v1/contacts` | **Preserve** | Plan quota + normalized email dedup. |
| `PUT /api/contacts/{id}` | `PATCH /api/v1/contacts/{id}` | **Preserve** | Keep `user_id` ownership check. |
| `DELETE /api/contacts/{id}` | `DELETE /api/v1/contacts/{id}` | **Preserve** | Single delete. |
| `DELETE /api/contacts/all` | `DELETE /api/v1/contacts/all` | **Preserve** | Keep static route **above** `/{id}`. |
| `POST /api/contacts/bulk-delete` | `POST /api/v1/contacts/bulk-delete` | **Preserve** | Bulk delete by IDs. |
| `POST /api/contacts/bulk-assign-resume` | `POST /api/v1/contacts/bulk-assign-resume` | **Preserve** | Bulk assign resume (`preserve_existing` option). |
| `POST /api/contacts/import` | `POST /api/v1/contacts/import` | **Improve** | Async Celery job for large CSV/Excel/PDF files; return detailed `{ added, duplicates, invalid, skipped_quota }`. |
| `GET /api/contacts/export` | `GET /api/v1/contacts/export` | **Improve** | Neutralize Excel/CSV formula injection (`=`, `+`, `-`, `@`). |
| *(missing)* | `GET /api/v1/companies` / `POST` / `PATCH` | **Add** | Expose existing `companies` table for company-level grouping & research notes. |
| `GET /api/resumes` | `GET /api/v1/resumes` | **Preserve** | Metadata only (never binary). |
| `POST /api/resumes` | `POST /api/v1/resumes` | **Improve** | Store encrypted PDF in private S3/R2 (behind storage adapter). |
| `GET /api/resumes/{id}/download` | `GET /api/v1/resumes/{id}/download` | **Preserve** | Authenticated streaming download (`Content-Disposition: attachment`). |
| `GET /api/resumes/{id}/preview` | `GET /api/v1/resumes/{id}/preview` | **Preserve** | Authenticated inline preview (`Content-Disposition: inline`). |
| `POST /api/resumes/{id}/default` | `POST /api/v1/resumes/{id}/default` | **Preserve** | Set default resume. |
| `POST /api/resumes/{id}/replace` | `POST /api/v1/resumes/{id}/replace` | **Preserve** | Replace file in place preserving assignments. |
| `DELETE /api/resumes/{id}` | `DELETE /api/v1/resumes/{id}` | **Preserve** | Also delete object from S3/R2 when migrated. |

### Templates, Drafts, Personalization & Approvals
| Current Route | Target `/api/v1` Endpoint | Disposition | Notes |
|---|---|---|---|
| *(missing)* | `GET/POST/DELETE /api/v1/templates` | **Add** | Expose `email_templates` CRUD + enforce `plan.max_templates`. |
| `GET /api/drafts` | `GET /api/v1/drafts` | **Improve** | Add pagination + filter (`needs_approval`, `approved`, `missing_draft`, `missing_pdf`). |
| `GET /api/drafts/{contact_id}` | `GET /api/v1/drafts/{contact_id}` | **Preserve** | Single draft detail + resume metadata. |
| `POST /api/drafts` | `PUT /api/v1/drafts/{contact_id}` | **Preserve** | Save/edit/approve single contact. |
| `POST /api/drafts/generate` | `POST /api/v1/drafts/generate` | **Improve** | Enforce `plan.ai_generation_daily` quota; track usage in `user_usage`. |
| `POST /api/drafts/generate-batch` | `POST /api/v1/drafts/generate-batch` | **Replace (Async)** | Enqueue Celery task (`202 { "job_id" }`); track live progress & quota. |
| `POST /api/drafts/approve-batch` | `POST /api/v1/drafts/approve-batch` | **Preserve** | Non-destructive approval keeping unique subject/body per company. |
| `POST /api/drafts/apply-all` | `POST /api/v1/drafts/apply-all` | **Preserve** | Keep behind explicit confirmation flag (`confirm_overwrite: true`). |

### Sending, Campaigns, Replies, Analytics & Settings
| Current Route | Target `/api/v1` Endpoint | Disposition | Notes |
|---|---|---|---|
| *(missing)* | `POST /api/v1/send/test` | **Add** | Send 1 real test email to user's own Gmail; set `user_settings.test_verified_at`. |
| `POST /api/send/batch` | `POST /api/v1/campaigns/send` | **Replace (Async)** | Enqueue Celery batch campaign (`202 { "campaign_id", "job_id" }`), enforcing `batch_send_limit` & `send_delay_seconds`. |
| *(missing)* | `GET /api/v1/campaigns` / `GET /api/v1/campaigns/{id}` | **Add** | Live campaign progress, status, sent/failed/skipped counts. |
| *(missing)* | `POST /api/v1/campaigns/{id}/pause` / `resume` / `cancel` | **Add** | Cooperative Redis flag checked between individual sends. |
| `GET /api/history` | `GET /api/v1/history` | **Improve** | Add pagination, search, status filter, Excel export. |
| `GET /api/replies` | `GET /api/v1/replies` | **Improve** | Add pagination. |
| `GET /api/replies/{id}` | `GET /api/v1/replies/{id}` | **Preserve** | Auto-marks read on open. |
| `POST /api/replies/{id}/read` | `PATCH /api/v1/replies/{id}/read` | **Preserve** | Toggle Read/Unread. |
| `GET /api/analytics` | `GET /api/v1/analytics` | **Improve** | SQL `GROUP BY` aggregation + reply category breakdown + date-range filter. |
| `POST /api/profile` | `PUT /api/v1/profile` | **Preserve** | Profile + skills + projects + links. |
| `POST /api/settings` | `PUT /api/v1/settings` | **Preserve** | Send defaults & notification prefs. |
| *(missing)* | `GET /api/v1/jobs/{job_id}` | **Add** | Celery task status & progress (`PENDING` / `PROGRESS` / `SUCCESS` / `FAILURE`). |
| `GET /healthz` | `GET /healthz` | **Improve** | Add Redis & DB ping checks (separate `/livez` and `/readyz`). |
