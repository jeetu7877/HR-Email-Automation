"""Database engine, schema init, PostgreSQL RLS enforcement, and per-user session context."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from saas.models import Base

logger = logging.getLogger(__name__)

# All tables isolated by user_id via PostgreSQL Row Level Security (RLS)
RLS_TABLES = (
    "user_profiles",
    "gmail_connections",
    "hr_contacts",
    "resume_files",
    "email_drafts",
    "email_campaigns",
    "email_send_history",
    "user_settings",
    "email_templates",
    "subscriptions",
    "user_sessions",
    "verification_tokens",
    "email_verification_tokens",
    "password_reset_tokens",
    "user_usage",
)

# Permanent database-level duplicate-send unique partial index (PostgreSQL & SQLite!)
UNIQUE_SENT_INDEX_SQL = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_live_sent_per_user
ON email_send_history (user_id, normalized_email)
WHERE send_mode = 'live' AND status = 'Sent'
"""


def build_engine(database_url: str) -> Engine:
    is_sqlite = database_url.startswith("sqlite")
    kwargs = {"pool_pre_ping": True, "future": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs.update({"pool_size": 5, "max_overflow": 10, "pool_recycle": 300})
    engine = create_engine(database_url, **kwargs)
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    return engine


def init_database(engine: Engine) -> None:
    """Create tables, safe additive column migrations, duplicate-send index, seed plans, and RLS policies."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        # Safe additive migrations for existing deployed databases (preserves all records!)
        if engine.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE hr_contacts ADD COLUMN IF NOT EXISTS designation VARCHAR(160) NOT NULL DEFAULT ''"))
            conn.execute(text("ALTER TABLE hr_contacts ADD COLUMN IF NOT EXISTS linkedin_url VARCHAR(500) NOT NULL DEFAULT ''"))
        else:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(hr_contacts)")).fetchall()}
            if "designation" not in cols:
                conn.execute(text("ALTER TABLE hr_contacts ADD COLUMN designation VARCHAR(160) NOT NULL DEFAULT ''"))
            if "linkedin_url" not in cols:
                conn.execute(text("ALTER TABLE hr_contacts ADD COLUMN linkedin_url VARCHAR(500) NOT NULL DEFAULT ''"))

        conn.execute(text(UNIQUE_SENT_INDEX_SQL))
        # Seed subscription_plans idempotently
        for code, name, mc, dl, mr, pl in [
            ("free", "Free", 50, 20, 3, "$0 / month"),
            ("pro", "Pro", 5000, 250, 50, "Coming Soon"),
            ("owner", "Owner", 50000, 500, 200, "Internal"),
        ]:
            if engine.dialect.name == "postgresql":
                conn.execute(
                    text(
                        "INSERT INTO subscription_plans (code, name, max_contacts, daily_email_limit, max_resumes, price_label) "
                        "VALUES (:c, :n, :mc, :dl, :mr, :pl) ON CONFLICT (code) DO NOTHING"
                    ),
                    {"c": code, "n": name, "mc": mc, "dl": dl, "mr": mr, "pl": pl},
                )
            else:
                conn.execute(
                    text(
                        "INSERT OR IGNORE INTO subscription_plans (code, name, max_contacts, daily_email_limit, max_resumes, price_label) "
                        "VALUES (:c, :n, :mc, :dl, :mr, :pl)"
                    ),
                    {"c": code, "n": name, "mc": mc, "dl": dl, "mr": mr, "pl": pl},
                )
        if engine.dialect.name == "postgresql":
            apply_postgres_rls(conn)


def apply_postgres_rls(conn) -> None:
    """Enable strict tenant-isolated Row Level Security policies on every user-owned table.

    Note: PostgreSQL table owners bypass RLS unless FORCE ROW LEVEL SECURITY is enabled.
    When `app.current_user_id` is empty/unset, tenant queries fail closed (0 rows) while
    `app.bypass_rls = 'on'` is explicitly set ONLY inside trusted system operations
    (auth lookup, OAuth callback creation, migration script).
    """
    for table in RLS_TABLES:
        conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        conn.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        policy_name = f"rls_tenant_{table}"
        conn.execute(text(f"DROP POLICY IF EXISTS {policy_name} ON {table}"))
        conn.execute(
            text(
                f"""
                CREATE POLICY {policy_name} ON {table}
                USING (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR user_id = NULLIF(current_setting('app.current_user_id', true), '')
                )
                WITH CHECK (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR user_id = NULLIF(current_setting('app.current_user_id', true), '')
                )
                """
            )
        )
    logger.info("PostgreSQL Row Level Security policies applied to %d tables.", len(RLS_TABLES))


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_rls_user(session: Session, user_id: str) -> None:
    """Bind the PostgreSQL session strictly to one authenticated user_id for RLS."""
    if session.bind and session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
        session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": user_id})


def set_rls_system_bypass(session: Session) -> None:
    """Explicitly allow trusted system operations (signup/login/token lookup/migration) past RLS."""
    if session.bind and session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        session.execute(text("SELECT set_config('app.current_user_id', '', true)"))


@contextmanager
def tenant_session(session_factory: sessionmaker[Session], user_id: str) -> Iterator[Session]:
    session = session_factory()
    try:
        set_rls_user(session, user_id)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def system_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        set_rls_system_bypass(session)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
