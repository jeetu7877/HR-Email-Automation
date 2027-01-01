# FEATURE_PARITY_REPORT.md — HR Connect AI

> Side-by-side parity matrix between the legacy Jinja SSR frontend and the new **React + TypeScript** frontend.

| Feature | Legacy SSR | React SPA | Status | Notes |
|---|---|---|---|---|
| Email/Password Sign Up & Login | `/signup`, `/login` | `Signup.tsx`, `Login.tsx` | **Complete** | Pure JSON `/api/spa/auth/*` with HTTP-only session cookie + CSRF |
| Google Sign-In | `/auth/google/login` | `Login.tsx` | **Complete** | Reuses backend Web OAuth redirect |
| Email Verification | `GET /verify-email` | `VerifyEmail.tsx` (`POST`) | **Improved** | Prevents email-scanner prefetch consuming single-use tokens |
| Forgot & Reset Password | `/forgot-password`, `/reset-password` | `AuthExtras.tsx` | **Complete** | Anti-enumeration generic messages preserved |
| Dashboard (Real KPIs & Charts) | `dashboard.html` | `Dashboard.tsx` | **Improved** | Adds Recharts activity bar chart, recent replies, pending follow-ups |
| HR Contact CRUD + Search + Filter | `contacts.html` | `Contacts.tsx` | **Complete** | Desktop table + responsive mobile cards |
| CSV / Excel / PDF Contact Import & Export | `contacts.html` | `Contacts.tsx` | **Complete** | Reuses `/api/contacts/import` and `/export` |
| Bulk Delete, Delete All, Bulk Resume Assign | `contacts.html` | `Contacts.tsx` | **Complete** | Exact parity |
| Resume Library (Upload, Preview, Download, Default, Delete) | `resumes.html` | `Resumes.tsx` | **Complete** | Reuses encrypted private storage |
| AI Company-Wise Generator | `generator.html` | `Generator.tsx` | **Complete** | Batch generate, edit, regenerate, approve selected |
| Email Composer | `composer.html` | `Composer.tsx` | **Complete** | Single contact edit + warned optional Master Template |
| Dedicated Non-Destructive Approvals | `preview.html` (`/approvals`) | `Approvals.tsx` | **Complete** | Preserves unique drafts on `Approve All Ready` |
| Campaigns & Send Center | `send_center.html` | `Campaigns.tsx` | **Improved** | Adds **Campaign History** panel from `email_campaigns` |
| Sent Emails History & Detail Modal | `sent_emails.html` | `SentEmails.tsx` | **Complete** | Exact parity |
| HR Replies Inbox + AI Classification + Sync | `replies.html` | `Replies.tsx` | **Complete** | Auto-mark read on open, Open in Gmail, original email view |
| Automated Follow-up Drafts | `followups.html` | `FollowUpDrafts.tsx` | **Complete** | Configurable delay, Check Now, Preview, Open Draft, Regenerate, Not Needed |
| Email Templates CRUD | *(DB only)* | `Templates.tsx` | **NEW / Complete** | Full Create/Edit/Delete/Set Default via `/api/spa/templates` |
| Analytics Dashboard | `analytics.html` | `Analytics.tsx` | **Improved** | Adds Recharts Reply Category Pie Chart + Company reply counts |
| Settings (Gmail, Profile, Limits, Sessions, Password) | `gmail.html`, `profile.html`, `settings.html` | `Settings.tsx` | **Complete** | Consolidated cleanly into one structured Settings page |
| **Test Email Endpoint (`POST /api/send/test`)** | *Not in `saas/`* | *Not yet implemented* | **Gap (Backend)** | Exists only in legacy Streamlit; not added in this pass |
| **AI Draft Improve / AI Reply Suggestions** | *Not in `saas/`* | *Not yet implemented* | **Gap (Backend)** | Documented for next phase |
| **Unified Contact Conversation Timeline** | *Not in `saas/`* | *Not yet implemented* | **Gap (Backend)** | Sent/Replies/Follow-ups remain separate pages |
| **Enforced `batch_send_limit` & `send_delay_seconds`** | *Saved only* | *Saved only* | **Gap (Backend)** | Existing `send_batch` ignores both settings |
| **Campaign Scheduling (future `scheduled_at`)** | *Not in `saas/`* | *Not yet implemented* | **Gap (Backend)** | Daily follow-up scheduler works; campaign send is immediate |
| **Replace Resume PDF button in UI** | `resumes.html` | `resumesService.replace()` ready | **Minor Gap** | Service method exists; add quick file input button in `Resumes.tsx` |
| **Gmail Sync History Table in Settings** | `gmail.html` | `authService.syncHistory()` ready | **Minor Gap** | Service method exists; add collapsible table in `Settings.tsx` |
