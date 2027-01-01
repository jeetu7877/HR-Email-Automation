# DATABASE_MIGRATION_PLAN.md — HR Connect AI

> Read-only database audit and migration strategy covering **local SQLite (`database/emails.db`)**, **active PostgreSQL (`saas/models.py`)**, and target production **PostgreSQL + Alembic + S3/R2**.

---

## 1. Current Databases Discovered

### A. Legacy Single-User SQLite (`database/emails.db` — 1.22 MB)
*Preserved untouched & gitignored.*

| Table | Rows | Key Columns |
|---|---|---|
| `contacts` | **145** | `id`, `company_name`, `email`, `normalized_email`, `status`, `subject`, `body`, `body_html`, `resume_filename`, `resume_path`, `resume_size`, `resume_uploaded_at`, `approved`, `gmail_message_id`, `sent_at`, `last_contacted`, `error_message`, `attempt_count`, `hr_name`, `company_website`, `job_role`, `notes`, `is_blocked`, `in_progress` |
| `email_send_history` | **88** | `id`, `contact_id`, `campaign_id`, `company_name`, `normalized_email`, `subject`, `body`, `body_html`, `resume_filename`, `resume_path`, `send_mode`, **`sent_status`**, **`sent_timestamp`**, `gmail_message_id`, **`error_details`**, **`attempt_count`** |
| `send_logs` | **88** | `id`, `contact_id`, `company_name`, `recipient_email`, `subject`, `body`, `body_html`, `resume_filename`, `resume_path`, `send_mode`, `status`, `gmail_message_id`, `error_message`, `attempt_count`, `campaign_id`, `created_at` |
| `resume_files` | **88** | `id`, `contact_id`, `display_name`, `category`, `filename`, `stored_path`, `file_size`, `sha256_prefix`, `is_default`, `uploaded_at` |
| `resume_library` | **1** | `id`, **`display_name`**, `category`, `filename`, `stored_path`, `file_size`, `sha256_prefix`, `is_default` |
| `email_campaigns` | **1** | `id`, `name`, `mode`, `total_selected`, `eligible_count`, `already_sent_count`, `missing_pdf_count`, `sent_count`, `failed_count`, `status` |
| `email_drafts` | **1** | `id`, `contact_id`, `subject`, `body`, `body_html`, `resume_filename`, `resume_path`, `approved` |
| `app_state` | **3** | `key`, `value`, `updated_at` |
| `email_templates` | **0** | `id`, `name`, `subject`, `body`, `is_default` |

### B. Active Multi-Tenant Schema (`saas/models.py` → Render PostgreSQL `hr-connect-db` & local `database/saas_local.db`)
22 SQLAlchemy tables — **20 covered by PostgreSQL `FORCE ROW LEVEL SECURITY`**:

- **Global / Auth System:** `users`, `subscription_plans` (seeded: `free`, `pro`, `owner`), `audit_logs`
- **Identity & Security (RLS):** `user_profiles`, `user_sessions`, `email_verification_tokens`, `password_reset_tokens`, **`verification_tokens` *(redundant/unused!)***, `subscriptions`, `user_settings`, `user_usage`
- **Outreach & Contacts (RLS):** `companies`, `hr_contacts`, `resume_files`, `email_templates`, `email_drafts`, `email_campaigns`, `email_send_history`
- **Gmail & Reply Tracking (RLS):** `gmail_connections`, `gmail_threads`, `hr_replies`, `reply_classifications`, `email_sync_history`

**Critical Existing Constraint (Preserve!):**
```sql
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_live_sent_per_user
ON email_send_history (user_id, normalized_email)
WHERE send_mode = 'live' AND status = 'Sent';
```

---

## 2. Issues & Bugs Found in Current DB Layer

### Bug 1 — `scripts/migrate_sqlite_to_postgres.py` Column Mismatches (HIGH)
Running the existing migration script against `database/emails.db` will fail or drop data due to mismatched column names:

| Table | Script Expects | Actual Column in `database/emails.db` | Impact |
|---|---|---|---|
| `resume_library` | `lr["label"]` | `display_name` | Falls back or raises `IndexError` |
| `email_send_history` | `hr["recipient_email"]` | *(absent — only `normalized_email`)* | Evaluated safely only if falsy; crashes on direct key lookup |
| `email_send_history` | `hr["status"]` | **`sent_status`** | `IndexError` / wrong status |
| `email_send_history` | `hr["sent_at"]` | **`sent_timestamp`** | `sent_at` lost / replaced with `now()` |
| `email_send_history` | `hr["error_message"]` | **`error_details`** | Errors dropped |
| `email_send_history` | `hr["attempts"]` | **`attempt_count`** | Attempt count lost |
| `email_drafts` / `email_campaigns` | Declared in `stats` dict | Not migrated at all | Drafts & campaigns skipped |

### Issue 2 — No Alembic Migrations (MEDIUM)
`saas/db.py:init_database()` runs `Base.metadata.create_all()` + hardcoded `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` lists. This cannot safely handle column renames, type changes, constraints, data backfills, or rollbacks.

### Issue 3 — Redundant Unused Table `verification_tokens` (LOW)
`saas/models.py` defines `verification_tokens`, while `saas/routes/auth.py` exclusively uses `email_verification_tokens` and `password_reset_tokens`. Mark deprecated and drop in a clean Alembic revision after confirming 0 rows in production.

### Issue 4 — PDF Blobs in PostgreSQL `BYTEA` (HIGH for Scale)
`resume_files.encrypted_content` stores up to 20 MB per PDF inside PostgreSQL. At 500 users × 3 resumes × 2 MB = **3 GB of DB bloat**, slowing backups, replication, and memory usage. Migrate to **private S3 / Cloudflare R2** (already anticipated by the `storage_provider` column: `postgres_enc` | `s3`!).

### Issue 5 — Free PostgreSQL 30-Day Expiry (CRITICAL Operational Risk)
`render.yaml` provisions `hr-connect-db` on `plan: free`, which Render deletes 30 days after creation. Must migrate to a permanent managed PostgreSQL instance (e.g., Render Starter, Neon, or Supabase) with automated daily backups before expiry.

### Issue 6 — Database Role Owns Tables + Can Bypass RLS (MEDIUM)
The application connects with the table-owner role and sets `app.bypass_rls = 'on'` via `system_session()`. Split into:
- `hr_migrator` (DDL + owner, used ONLY by Alembic)
- `hr_app` (non-owner DML-only role with strictly scoped RLS policies)

### Issue 7 — Missing Indexes & Tables for Celery Job Tracking (MEDIUM)
Add:
- `background_jobs` table (`id`, `user_id`, `job_type`, `celery_task_id`, `status`, `progress_current`, `progress_total`, `result_json`, `error_message`, `created_at`, `updated_at`) for reliable UI polling across restarts.
- `campaign_items` (optional per-contact status inside a campaign) for pause/resume precision.
- Composite index `ix_hr_contacts_user_company` on `(user_id, company_name)` and `ix_email_send_history_user_sent_at` on `(user_id, sent_at DESC)`.
- Missing FK/enum check on `hr_contacts.status` (currently free `VARCHAR(24)`, no CHECK constraint — values include `Pending`, `Draft`, `Approved`, `Sending`, `Sent`, `Failed`, `HR Replied`, `Opted Out`).

---

## 3. Step-by-Step Zero-Data-Loss Migration Plan

1. **Snapshot & Backup First:**
   - Run `pg_dump` against Render PostgreSQL `hr-connect-db`.
   - Keep `database/emails.db` strictly read-only.
2. **Initialize Alembic (Baseline Revision `0001`):**
   - Adopt current `saas/models.py` schema as revision `0001` using `alembic stamp head` on existing production DB (never drop tables!).
   - Move `apply_postgres_rls()` and `idx_unique_live_sent_per_user` into explicit Alembic migration helpers.
3. **Provision Permanent PostgreSQL:**
   - Restore `pg_dump` into permanent PostgreSQL instance (with Point-in-Time Recovery / daily backups).
   - Verify row counts on every table match 1:1.
4. **Fix & Run Legacy SQLite Import (if desired by owner):**
   - Fix column mappings in `scripts/migrate_sqlite_to_postgres.py` (with `--dry-run` flag).
   - Run idempotently into the owner's account; verify `145` contacts and `88` send history rows preserve the permanent duplicate-send lock.
5. **Dual-Read / Dual-Write Migration for Resume PDFs (PostgreSQL → S3/R2):**
   - Add S3/R2 storage adapter alongside `postgres_enc`.
   - New uploads write encrypted blobs to S3/R2 (`storage_provider = 's3'`).
   - Run background backfill script encrypting/uploading existing `postgres_enc` rows, verifying SHA-256 matches before nulling `encrypted_content`.
6. **Add New Tables (Revision `0002`):**
   - Create `background_jobs` + `campaign_items` (both with `user_id` + `FORCE RLS`), add missing indexes, add `CHECK` constraints, and deprecate `verification_tokens` (drop in Revision `0003` once verified empty).
7. **Split DB Roles:**
   - Update Render web + Celery worker `DATABASE_URL` to restricted `hr_app` role; run `alembic upgrade head` using `MIGRATION_DATABASE_URL` (`hr_migrator`).
