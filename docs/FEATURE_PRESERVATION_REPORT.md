# FEATURE_PRESERVATION_REPORT.md — HR Connect AI

> Verification of all existing features after archiving `ui/` / legacy Streamlit and polishing `frontend/`.

| Feature | Backend Location | React Frontend Location | Test Status |
|---|---|---|---|
| Email/PW Auth, Verify, Reset, Sessions | `saas/routes/auth.py`, `saas/routes/spa_api.py` | `Login.tsx`, `Signup.tsx`, `AuthExtras.tsx`, `Settings.tsx` | **PASS** (`test_saas.py`, `test_spa_api.py`) |
| Google Sign-In & Per-User Gmail OAuth 2.0 | `saas/oauth.py`, `saas/routes/auth.py` | `Login.tsx`, `Settings.tsx` | **PASS (unit/refresh)**; live browser consent **NOT TESTED** |
| Gmail Connect, Disconnect, Auto-Sync Toggle, Sync History | `saas/routes/auth.py`, `saas/routes/api.py` | `Settings.tsx` *(Sync History added!)* | **PASS (API/build)** |
| HR Contacts CRUD, Import (CSV/Excel/PDF), Export, Bulk Delete, Delete All | `saas/routes/api.py`, `saas/email_utils.py` | `Contacts.tsx` | **PASS** (`test_saas.py`) |
| Resume Library (Upload, Preview, Download, Default, Delete, **Replace PDF**) | `saas/storage.py`, `saas/routes/api.py` | `Resumes.tsx` *(Replace PDF added!)* | **PASS** (`test_saas.py` replace test + build) |
| Company-Wise AI Personalized Email Generation | `saas/email_utils.py`, `saas/routes/api.py` | `Generator.tsx`, `Composer.tsx` | **PASS** (`test_replies_and_personalization.py`) |
| Dedicated Non-Destructive Email Approvals | `saas/routes/api.py` (`approve-batch`) | `Approvals.tsx` | **PASS** (`test_batch_approve_preserves_unique_emails_and_approvals_page`) |
| Email Sending & Permanent Duplicate Lock | `saas/routes/api.py` (`send/batch`), `saas/db.py` | `Campaigns.tsx`, `SentEmails.tsx` | **PASS (unit)**; real Gmail send **NOT TESTED** in this cleanup session |
| Campaign History | `saas/routes/spa_api.py` (`/api/spa/campaigns`) | `Campaigns.tsx` | **PASS** (`test_spa_api.py`) |
| Email Templates CRUD | `saas/routes/spa_api.py` (`/api/spa/templates*`) | `Templates.tsx` | **PASS** (`test_spa_api.py`) |
| HR Reply Tracking & AI Classification | `saas/reply_tracker.py` | `Replies.tsx` | **PASS** (`test_replies_and_personalization.py`) |
| Automated Follow-up Drafts (Daily Job + Late Reply Auto-Cancel) | `saas/followup_service.py`, `saas/main.py` | `FollowUpDrafts.tsx` | **PASS** (`test_followups.py`) |
| Real Dashboard & Analytics (Recharts) | `saas/routes/spa_api.py` | `Dashboard.tsx`, `Analytics.tsx` | **PASS** (`test_spa_api.py` + build) |
| Legacy Jinja SSR Fallback | `saas/routes/pages.py`, `saas/templates/*`, `saas/static/*` | Preserved untouched for Render prod | **PASS** (`/dashboard` → `200`) |

### Intentionally Unchanged Backend Gaps
- `POST /api/send/test` is not implemented in `saas/`.
- `send_batch()` executes synchronously and does not yet enforce `batch_send_limit` or `send_delay_seconds`.
- AI draft improvement & AI reply suggestions are not implemented yet.
- Unified per-contact conversation timeline is not implemented yet.
