"""Centralized configuration management for HR Connect AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

APP_NAME = "HR Connect AI"
APP_TAGLINE = "Your Smart Career Outreach Assistant"

DEFAULT_SUBJECT = (
    "Application for Software Engineering Internship – Jeetu Yadav | NIT Jalandhar"
)

# Least-privilege scopes: send email + read authenticated sender's email address only.
# Does NOT request permission to read, modify, or delete inbox messages.
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/userinfo.email",
    "openid",
]


def _resolve_path(raw_path: str, fallback: str) -> Path:
    value = (raw_path or fallback).strip()
    path = Path(value)
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


def _parse_int(raw_value: str | None, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(str(raw_value).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _parse_bool(raw_value: str | None, default: bool = True) -> bool:
    if raw_value is None or str(raw_value).strip() == "":
        return default
    return str(raw_value).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class AppConfig:
    base_dir: Path
    env_path: Path
    sender_name: str
    sender_email: str
    sender_phone: str
    sender_institution: str
    sender_degree: str
    sender_branch: str
    sender_graduation_year: str
    sender_cgpa: str
    sender_skills: str
    default_subject: str
    linkedin_url: str
    github_url: str
    leetcode_url: str
    test_email_address: str
    credentials_path: Path
    token_path: Path
    database_path: Path
    contacts_dir: Path
    resumes_dir: Path
    default_resume_filename: str
    daily_send_limit: int
    batch_send_limit: int
    send_delay_seconds: int
    max_send_retries: int
    notify_on_batch_complete: bool
    notify_on_failure: bool
    notify_daily_limit_warning: bool

    def ensure_directories(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.contacts_dir.mkdir(parents=True, exist_ok=True)
        self.resumes_dir.mkdir(parents=True, exist_ok=True)


def load_config() -> AppConfig:
    """Load configuration from .env (if present) and environment variables."""
    if ENV_PATH.exists():
        # Locally reload .env edits; on cloud platforms let platform env vars take precedence.
        is_cloud = bool(os.getenv("RENDER") or os.getenv("CLOUD_DEPLOY"))
        load_dotenv(dotenv_path=ENV_PATH, override=not is_cloud)

    config = AppConfig(
        base_dir=BASE_DIR,
        env_path=ENV_PATH,
        sender_name=os.getenv("SENDER_NAME", "Jeetu Yadav").strip() or "Jeetu Yadav",
        sender_email=os.getenv("SENDER_EMAIL", "").strip(),
        sender_phone=os.getenv("SENDER_PHONE", "").strip(),
        sender_institution=os.getenv("SENDER_INSTITUTION", "NIT Jalandhar").strip()
        or "NIT Jalandhar",
        sender_degree=os.getenv("SENDER_DEGREE", "").strip(),
        sender_branch=os.getenv("SENDER_BRANCH", "").strip(),
        sender_graduation_year=os.getenv("SENDER_GRADUATION_YEAR", "").strip(),
        sender_cgpa=os.getenv("SENDER_CGPA", "").strip(),
        sender_skills=os.getenv("SENDER_SKILLS", "").strip(),
        default_subject=os.getenv("DEFAULT_SUBJECT", DEFAULT_SUBJECT).strip()
        or DEFAULT_SUBJECT,
        linkedin_url=os.getenv("LINKEDIN_URL", "").strip(),
        github_url=os.getenv("GITHUB_URL", "").strip(),
        leetcode_url=os.getenv("LEETCODE_URL", "").strip(),
        test_email_address=os.getenv("TEST_EMAIL_ADDRESS", "").strip(),
        credentials_path=_resolve_path(
            os.getenv("GMAIL_CREDENTIALS_PATH", ""), "credentials.json"
        ),
        token_path=_resolve_path(os.getenv("GMAIL_TOKEN_PATH", ""), "token.json"),
        database_path=_resolve_path(
            os.getenv("DATABASE_PATH", ""), "database/emails.db"
        ),
        contacts_dir=_resolve_path(os.getenv("CONTACTS_DIR", ""), "contacts"),
        resumes_dir=_resolve_path(os.getenv("RESUMES_DIR", ""), "resumes"),
        default_resume_filename=os.getenv(
            "DEFAULT_RESUME_FILENAME", "Jeetu_Yadav_Resume.pdf"
        ).strip()
        or "Jeetu_Yadav_Resume.pdf",
        daily_send_limit=_parse_int(os.getenv("DAILY_SEND_LIMIT"), 30, 1, 500),
        batch_send_limit=_parse_int(os.getenv("BATCH_SEND_LIMIT"), 10, 1, 100),
        send_delay_seconds=_parse_int(os.getenv("SEND_DELAY_SECONDS"), 8, 1, 300),
        max_send_retries=_parse_int(os.getenv("MAX_SEND_RETRIES"), 2, 0, 3),
        notify_on_batch_complete=_parse_bool(os.getenv("NOTIFY_ON_BATCH_COMPLETE"), True),
        notify_on_failure=_parse_bool(os.getenv("NOTIFY_ON_FAILURE"), True),
        notify_daily_limit_warning=_parse_bool(
            os.getenv("NOTIFY_DAILY_LIMIT_WARNING"), True
        ),
    )
    config.ensure_directories()
    return config


def update_env_values(updates: Dict[str, str]) -> None:
    """Safely update non-secret configuration values in the local .env file."""
    allowed_keys = {
        "SENDER_NAME",
        "SENDER_EMAIL",
        "SENDER_PHONE",
        "SENDER_INSTITUTION",
        "SENDER_DEGREE",
        "SENDER_BRANCH",
        "SENDER_GRADUATION_YEAR",
        "SENDER_CGPA",
        "SENDER_SKILLS",
        "DEFAULT_SUBJECT",
        "LINKEDIN_URL",
        "GITHUB_URL",
        "LEETCODE_URL",
        "TEST_EMAIL_ADDRESS",
        "DAILY_SEND_LIMIT",
        "BATCH_SEND_LIMIT",
        "SEND_DELAY_SECONDS",
        "MAX_SEND_RETRIES",
        "DEFAULT_RESUME_FILENAME",
        "NOTIFY_ON_BATCH_COMPLETE",
        "NOTIFY_ON_FAILURE",
        "NOTIFY_DAILY_LIMIT_WARNING",
    }
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")

    for key, value in updates.items():
        if key not in allowed_keys:
            raise ValueError(f"Updating key '{key}' is not permitted via UI.")
        clean_value = str(value).replace("\r", "").replace("\n", "").strip()
        set_key(str(ENV_PATH), key, clean_value, quote_mode="never")
        os.environ[key] = clean_value
