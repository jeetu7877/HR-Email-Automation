"""Centralized multi-tenant SaaS configuration for HR Connect AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

if ENV_PATH.exists() and not (os.getenv("RENDER") or os.getenv("CLOUD_DEPLOY")):
    load_dotenv(dotenv_path=ENV_PATH, override=False)

APP_NAME = "HR Connect AI"
APP_TAGLINE = "Smart HR Outreach. Personalized Career Opportunities."

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
    "openid",
]

LOGIN_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


def _normalize_database_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        default_sqlite = BASE_DIR / "database" / "saas_local.db"
        default_sqlite.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{default_sqlite.as_posix()}"
    # Render gives postgres:// or postgresql:// — SQLAlchemy 2 + psycopg3 uses postgresql+psycopg://
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int, minimum: int = 1, maximum: int = 100000) -> int:
    try:
        val = int(str(os.getenv(name, "")).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, val))


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    app_base_url: str
    is_prod: bool
    database_url: str
    secret_key: str
    token_encryption_key: str
    session_cookie_name: str
    session_ttl_hours: int
    cookie_secure: bool
    # Google Web OAuth 2.0 (Sign-In + per-user Gmail Connect)
    google_client_id: str
    google_client_secret: str
    google_login_redirect_uri: str
    google_gmail_redirect_uri: str
    # Dedicated platform transactional email (HTTPS Brevo/Resend recommended on Render Free; SMTP fallback)
    brevo_api_key: str
    resend_api_key: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_app_password: str
    smtp_from_email: str
    smtp_from_name: str
    # Optional AI generation key (Gemini API)
    gemini_api_key: str
    # Reply sync background polling
    enable_background_sync: bool
    sync_interval_seconds: int
    # Automated daily follow-up draft generation (never sends automatically)
    enable_daily_followup_job: bool
    followup_default_delay_days: int
    followup_job_interval_seconds: int
    # Upload & rate limits
    max_resume_mb: int
    max_import_mb: int
    owner_email: str
    # Optional React SPA origin (CORS + OAuth post-login redirect)
    cors_origins: str
    frontend_url: str

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def smtp_configured(self) -> bool:
        return bool(
            self.brevo_api_key
            or self.resend_api_key
            or (self.smtp_host and self.smtp_user and self.smtp_app_password)
        )


def load_settings() -> Settings:
    app_env = os.getenv("APP_ENV", "production" if os.getenv("RENDER") else "development").strip().lower()
    is_prod = app_env == "production" or bool(os.getenv("RENDER"))
    base_url = (
        os.getenv("APP_BASE_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or "http://127.0.0.1:8000"
    ).rstrip("/")

    # Local dev fallback secrets ONLY when not in production; production MUST configure env vars.
    secret_key = os.getenv("SECRET_KEY", "").strip()
    token_key = os.getenv("TOKEN_ENCRYPTION_KEY", "").strip()
    if is_prod and not secret_key:
        raise RuntimeError("SECRET_KEY environment variable is required in production.")
    if is_prod and not token_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY environment variable is required in production.")
    if not secret_key:
        secret_key = "dev-only-insecure-secret-change-me-in-production-32bytes"
    if not token_key:
        token_key = secret_key

    google_client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    google_client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    login_redirect = (
        os.getenv("GOOGLE_LOGIN_REDIRECT_URI", "").strip()
        or f"{base_url}/auth/google/callback"
    )
    gmail_redirect = (
        os.getenv("GOOGLE_GMAIL_REDIRECT_URI", "").strip()
        or f"{base_url}/integrations/gmail/callback"
    )

    frontend_url = (os.getenv("FRONTEND_URL") or base_url).rstrip("/")
    if is_prod and any(h in frontend_url.lower() for h in ("localhost", "127.0.0.1")):
        frontend_url = base_url

    return Settings(
        app_name=APP_NAME,
        app_env=app_env,
        app_base_url=base_url,
        is_prod=is_prod,
        database_url=_normalize_database_url(os.getenv("DATABASE_URL", "")),
        secret_key=secret_key,
        token_encryption_key=token_key,
        session_cookie_name="hc_session",
        session_ttl_hours=_int_env("SESSION_TTL_HOURS", 168, 1, 720),
        cookie_secure=_bool_env("COOKIE_SECURE", is_prod),
        google_client_id=google_client_id,
        google_client_secret=google_client_secret,
        google_login_redirect_uri=login_redirect,
        google_gmail_redirect_uri=gmail_redirect,
        brevo_api_key=os.getenv("BREVO_API_KEY", "").strip(),
        resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
        smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        smtp_port=_int_env("SMTP_PORT", 587, 1, 65535),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_app_password=os.getenv("SMTP_APP_PASSWORD", "").strip(),
        smtp_from_email=(os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_USER") or "").strip(),
        smtp_from_name=os.getenv("SMTP_FROM_NAME", APP_NAME).strip() or APP_NAME,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        enable_background_sync=_bool_env("ENABLE_BACKGROUND_SYNC", True),
        sync_interval_seconds=_int_env("SYNC_INTERVAL_SECONDS", 300, 30, 86400),
        enable_daily_followup_job=_bool_env("ENABLE_DAILY_FOLLOWUP_JOB", True),
        followup_default_delay_days=_int_env("FOLLOWUP_DELAY_DAYS", 5, 1, 90),
        followup_job_interval_seconds=_int_env("FOLLOWUP_JOB_INTERVAL_SECONDS", 86400, 300, 604800),
        max_resume_mb=_int_env("MAX_RESUME_MB", 20, 1, 50),
        max_import_mb=_int_env("MAX_IMPORT_MB", 15, 1, 50),
        owner_email=os.getenv("OWNER_EMAIL", "").strip().lower(),
        cors_origins=os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").strip(),
        frontend_url=frontend_url,
    )
