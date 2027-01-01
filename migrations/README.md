# Database Migrations — HR Connect AI

Active multi-tenant PostgreSQL & local SQLite schema management currently lives in:

- **`saas/models.py`** — Canonical SQLAlchemy 2.0 ORM definitions (23 tables including `follow_up_drafts`).
- **`saas/db.py`** — Idempotent startup `init_database()` with safe additive `ALTER TABLE` migrations (`_add_column_if_missing`), partial unique index `idx_unique_live_sent_per_user`, seed `subscription_plans`, and PostgreSQL `FORCE ROW LEVEL SECURITY` policies.
- **`saas/rls.sql`** — Standalone idempotent PostgreSQL RLS reference SQL for all tenant-isolated tables.
- **`scripts/migrate_sqlite_to_postgres.py`** — Legacy single-user SQLite → PostgreSQL owner migration helper (note column-name mismatch warnings documented in `docs/DATABASE_MIGRATION_PLAN.md`).

> Per project safety rules, no destructive migration or Alembic rewrite was performed during the architecture cleanup.
