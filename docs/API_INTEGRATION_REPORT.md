# API_INTEGRATION_REPORT.md — HR Connect AI

> Complete mapping of every React service method to real FastAPI backend endpoints.

## 1. Auth & Account (`src/services/auth.service.ts`)
| Service Call | Backend Route | Reused / New | Auth |
|---|---|---|---|
| `me()` | `GET /api/spa/me` | **New (additive)** | Cookie session |
| `login()` | `POST /api/spa/auth/login` | **New (additive)** | CSRF |
| `signup()` | `POST /api/spa/auth/signup` | **New (additive)** | CSRF |
| `logout()` | `POST /api/spa/auth/logout` | **New (additive)** | Cookie session |
| `verifyEmail()` | `POST /api/spa/auth/verify-email` | **New (additive)** | Link Token |
| `verifyOtp()` | `POST /api/spa/auth/verify-otp` | **New (additive)** | CSRF (6-digit OTP, 15m TTL, max 5 wrong attempts) |
| `resendVerification()` | `POST /api/spa/auth/resend-verification` | **New (additive)** | CSRF (60s server-side cooldown, anti-enumeration) |
| `forgotPassword()` | `POST /api/spa/auth/forgot-password` | **New (additive)** | CSRF |
| `resetPassword()` | `POST /api/spa/auth/reset-password` | **New (additive)** | CSRF + Token |
| `sessions()` | `GET /api/spa/account/sessions` | **New (additive)** | Cookie session |
| `revokeSession()` | `DELETE /api/account/sessions/{id}` | **Existing** | Session + CSRF |
| `changePassword()` | `POST /api/account/password` | **Existing** | Session + CSRF |
| `disconnectGmail()` | `POST /api/gmail/disconnect` | **Existing** | Session + CSRF |
| `toggleGmailSync()` | `POST /api/gmail/sync-settings` | **Existing** | Session + CSRF |
| `syncHistory()` | `GET /api/sync/history` | **Existing** | Session |
| Google Sign-In link | `GET /auth/google/login` | **Existing** | Browser redirect |
| Gmail Connect link | `GET /integrations/gmail/connect?email=` | **Existing** | Browser redirect |

## 2. Contacts & Resumes (`src/services/contacts.service.ts`)
| Service Call | Backend Route | Status |
|---|---|---|
| `contactsService.list/create/update/remove` | `GET/POST/PUT/DELETE /api/contacts` | **Existing (Reused)** |
| `contactsService.bulkDelete/deleteAll` | `POST /api/contacts/bulk-delete`, `DELETE /api/contacts/all` | **Existing (Reused)** |
| `contactsService.bulkAssignResume` | `POST /api/contacts/bulk-assign-resume` | **Existing (Reused)** |
| `contactsService.importFile/exportUrl` | `POST /api/contacts/import`, `GET /api/contacts/export` | **Existing (Reused)** |
| `resumesService.list/upload/setDefault/replace/remove` | `/api/resumes/*` | **Existing (Reused)** |

## 3. Outreach, Approvals, Replies, Follow-ups, Templates & Analytics (`src/services/outreach.service.ts`)
| Service Call | Backend Route | Status |
|---|---|---|
| `draftsService.list/get/save/generateOne/generateBatch/approveBatch/applyAll` | `/api/drafts*` | **Existing (Reused)** |
| `emailsService.sendBatch/history` | `POST /api/send/batch`, `GET /api/history` | **Existing (Reused)** |
| `emailsService.campaigns` | `GET /api/spa/campaigns` | **New (additive)** |
| `emailsService.templates/create/update/delete` | `/api/spa/templates*` | **New (additive)** |
| `repliesService.list/detail/setRead/sync` | `/api/replies*` | **Existing (Reused)** |
| `followupsService.list/run/regenerate/dismiss/saveSettings` | `/api/followups*` | **Existing (Reused)** |
| `analyticsService.dashboard` | `GET /api/spa/dashboard` | **New (additive)** |
| `analyticsService.overview` | `GET /api/spa/analytics` | **New (additive)** |
| `analyticsService.saveProfile/saveSettings` | `POST /api/profile`, `POST /api/settings` | **Existing (Reused)** |

## 4. Security Notes
- Axios sends `withCredentials: true` (HTTP-only session cookie) and automatically injects `X-CSRF-Token` from `hc_csrf` cookie on every non-GET request.
- Zero credentials, API keys, or OAuth tokens are stored in frontend code or `localStorage`.
- One detail to address before **cross-domain** split deployment (e.g. Vercel + Render): OAuth callbacks (`/auth/google/callback`, `/integrations/gmail/callback`) currently redirect to relative paths (`/dashboard`, `/gmail`). Either serve the React `dist/` from FastAPI on the same domain (recommended!) or add `FRONTEND_URL` redirect support in `saas/routes/auth.py` with `SameSite=None; Secure` cookies.
