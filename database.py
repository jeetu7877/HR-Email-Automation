"""SQLite persistence, contact validation, deduplication, and Excel reporting."""

from __future__ import annotations

import io
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import pandas as pd
from email_validator import EmailNotValidError, validate_email
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

VALID_STATUSES = ("Pending", "Draft", "Sent", "Failed")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _today_prefix() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _safe_excel_value(value: Any) -> Any:
    """Prevent Excel formula injection for string values starting with dangerous chars."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def validate_email_address(raw_email: str) -> Tuple[bool, str, str]:
    """Validate email syntax strictly and return (is_valid, normalized_email, error_message)."""
    cleaned = str(raw_email or "").strip()
    if not cleaned:
        return False, "", "Email address is empty."
    try:
        info = validate_email(cleaned, check_deliverability=False)
        return True, info.normalized.lower(), ""
    except EmailNotValidError as exc:
        return False, cleaned.lower(), str(exc)


def validate_profile_url(url: str, allowed_hosts: Tuple[str, ...]) -> Tuple[bool, str]:
    """Validate that a profile link is a real HTTPS URL on the expected domain."""
    cleaned = (url or "").strip()
    if not cleaned:
        return False, "URL is empty."
    if any(token in cleaned.lower() for token in ("your_", "example.com", "placeholder")):
        return False, "URL appears to be a placeholder."
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        return False, "URL must start with https://."
    host = parsed.netloc.lower()
    if not any(host == h or host.endswith("." + h) for h in allowed_hosts):
        return False, f"URL domain must be one of: {', '.join(allowed_hosts)}."
    if not parsed.path or parsed.path == "/":
        return False, "URL must point to your profile page, not just the homepage."
    return True, ""


def _find_column(columns: List[str], candidates: Tuple[str, ...]) -> Optional[str]:
    normalized = {str(col).strip().lower().replace("_", " "): col for col in columns}
    for cand in candidates:
        if cand in normalized:
            return normalized[cand]
    for norm_name, original in normalized.items():
        if any(cand in norm_name for cand in candidates):
            return original
    return None


def _clean_company_label(raw_text: str) -> str:
    import re

    text = re.sub(r"^\s*\d+[\.\)\-:\s]+", "", str(raw_text or "")).strip()
    text = re.sub(r"\b(company\s*name|company|hr\s*email|email\s*id|email|hr|contact)\b\s*[:\-]?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[\|\t•·\-–—,:;]+$", "", text).strip()
    text = re.sub(r"^[\|\t•·\-–—,:;]+", "", text).strip()
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text[:100]


def _company_from_domain(email: str) -> str:
    generic = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "rediffmail.com"}
    parts = email.lower().split("@")
    if len(parts) != 2:
        return "Unknown Company"
    domain = parts[1].strip()
    if domain in generic:
        return "Unknown Company"
    root = domain.split(".")[0].replace("-", " ").replace("_", " ").strip()
    return root.title() if root else "Unknown Company"


def extract_contacts_from_pdf(source: Any) -> pd.DataFrame:
    """Extract Company Name and HR Email ID pairs from a multi-company HR contacts PDF."""
    import re
    from pypdf import PdfReader

    if isinstance(source, (bytes, bytearray)):
        reader = PdfReader(io.BytesIO(bytes(source)))
    elif hasattr(source, "read"):
        raw = source.read()
        if hasattr(source, "seek"):
            try:
                source.seek(0)
            except Exception:
                pass
        if isinstance(raw, str):
            raw = raw.encode("utf-8", errors="ignore")
        reader = PdfReader(io.BytesIO(raw))
    else:
        reader = PdfReader(str(source))

    email_re = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    rows: List[Dict[str, str]] = []
    seen_emails: set[str] = set()
    prev_company_candidate = ""

    for page in reader.pages:
        text = page.extract_text() or ""
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            found_emails = email_re.findall(line)
            if not found_emails:
                cleaned = _clean_company_label(line)
                if cleaned and len(cleaned) >= 2 and not re.match(r"^(page\s*\d+|sr\.?\s*no\.?|s\.?\s*no\.?)$", cleaned, re.IGNORECASE):
                    prev_company_candidate = cleaned
                continue

            for em in found_emails:
                em_norm = em.strip().lower()
                if em_norm in seen_emails:
                    continue
                seen_emails.add(em_norm)

                # Prefer text on the same line before/without the email
                without_em = email_re.sub(" ", line).strip()
                company = _clean_company_label(without_em)
                if len(company) < 2 and prev_company_candidate:
                    company = prev_company_candidate
                if len(company) < 2:
                    company = _company_from_domain(em_norm)

                rows.append({"Company Name": company, "HR Email ID": em_norm})
            prev_company_candidate = ""

    if not rows:
        raise ValueError(
            "No email addresses were found inside this PDF. "
            "Make sure the PDF contains selectable text (not a scanned image)."
        )
    return pd.DataFrame(rows, columns=["Company Name", "HR Email ID"])


def load_dataframe_from_source(source: Any, filename: str = "") -> pd.DataFrame:
    """Read CSV, Excel (.xlsx/.xls), or HR contacts PDF into a DataFrame."""
    name = (filename or getattr(source, "name", "") or str(source)).lower()
    if name.endswith(".csv"):
        return pd.read_csv(source, dtype=str, keep_default_na=False)
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(source, dtype=str, keep_default_na=False, engine="openpyxl")
    if name.endswith(".pdf"):
        return extract_contacts_from_pdf(source)
    raise ValueError("Unsupported file format. Please upload a .csv, .xlsx, or .pdf file.")


class EmailDatabase:
    """SQLite database wrapper managing HR contacts, send logs, and safety state."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    status TEXT NOT NULL DEFAULT 'Pending'
                        CHECK(status IN ('Pending', 'Draft', 'Sent', 'Failed')),
                    subject TEXT DEFAULT '',
                    body TEXT DEFAULT '',
                    resume_filename TEXT DEFAULT '',
                    approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0, 1)),
                    gmail_message_id TEXT DEFAULT '',
                    sent_at TEXT DEFAULT '',
                    error_message TEXT DEFAULT '',
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS send_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_id INTEGER,
                    company_name TEXT DEFAULT '',
                    recipient_email TEXT NOT NULL COLLATE NOCASE,
                    subject TEXT NOT NULL,
                    resume_filename TEXT DEFAULT '',
                    send_mode TEXT NOT NULL CHECK(send_mode IN ('test', 'live')),
                    status TEXT NOT NULL CHECK(status IN ('Sent', 'Failed')),
                    gmail_message_id TEXT DEFAULT '',
                    error_message TEXT DEFAULT '',
                    attempt_count INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(contact_id) REFERENCES contacts(id) ON DELETE SET NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_contacts_status ON contacts(status);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_send_logs_recipient_mode "
                "ON send_logs(recipient_email, send_mode, status);"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS email_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            # Safe additive migrations for existing SQLite databases.
            self._ensure_column(conn, "contacts", "last_contacted", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "body_html", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "hr_name", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "notes", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "resume_path", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "company_website", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "job_role", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "resume_size", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "contacts", "resume_uploaded_at", "TEXT DEFAULT ''")
            self._ensure_column(conn, "contacts", "is_blocked", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "contacts", "in_progress", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "contacts", "normalized_email", "TEXT DEFAULT ''")
            conn.execute(
                "UPDATE contacts SET normalized_email = LOWER(TRIM(email)) "
                "WHERE normalized_email IS NULL OR normalized_email = ''"
            )

            self._ensure_column(conn, "send_logs", "body", "TEXT DEFAULT ''")
            self._ensure_column(conn, "send_logs", "body_html", "TEXT DEFAULT ''")
            self._ensure_column(conn, "send_logs", "resume_path", "TEXT DEFAULT ''")
            self._ensure_column(conn, "send_logs", "campaign_id", "INTEGER")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS resume_library (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    display_name TEXT NOT NULL,
                    category TEXT DEFAULT 'General',
                    filename TEXT NOT NULL UNIQUE,
                    stored_path TEXT NOT NULL,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    sha256_prefix TEXT DEFAULT '',
                    is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS resume_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_id INTEGER,
                    display_name TEXT NOT NULL,
                    category TEXT DEFAULT 'Custom',
                    filename TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    sha256_prefix TEXT DEFAULT '',
                    is_default INTEGER NOT NULL DEFAULT 0 CHECK(is_default IN (0, 1)),
                    uploaded_at TEXT NOT NULL,
                    FOREIGN KEY(contact_id) REFERENCES contacts(id) ON DELETE SET NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS email_drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_id INTEGER NOT NULL UNIQUE,
                    subject TEXT DEFAULT '',
                    body TEXT DEFAULT '',
                    body_html TEXT DEFAULT '',
                    resume_filename TEXT DEFAULT '',
                    resume_path TEXT DEFAULT '',
                    approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0, 1)),
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(contact_id) REFERENCES contacts(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS email_campaigns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    mode TEXT NOT NULL CHECK(mode IN ('all_unsent', 'manual')),
                    total_selected INTEGER NOT NULL DEFAULT 0,
                    eligible_count INTEGER NOT NULL DEFAULT 0,
                    already_sent_count INTEGER NOT NULL DEFAULT 0,
                    missing_pdf_count INTEGER NOT NULL DEFAULT 0,
                    sent_count INTEGER NOT NULL DEFAULT 0,
                    failed_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending', 'running', 'paused', 'stopped', 'completed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS email_send_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_id INTEGER,
                    campaign_id INTEGER,
                    company_name TEXT DEFAULT '',
                    normalized_email TEXT NOT NULL COLLATE NOCASE,
                    subject TEXT NOT NULL,
                    body TEXT DEFAULT '',
                    body_html TEXT DEFAULT '',
                    resume_filename TEXT DEFAULT '',
                    resume_path TEXT DEFAULT '',
                    send_mode TEXT NOT NULL CHECK(send_mode IN ('test', 'live')),
                    sent_status TEXT NOT NULL CHECK(sent_status IN ('Sent', 'Failed', 'Processing')),
                    sent_timestamp TEXT NOT NULL,
                    gmail_message_id TEXT DEFAULT '',
                    error_details TEXT DEFAULT '',
                    attempt_count INTEGER NOT NULL DEFAULT 1,
                    FOREIGN KEY(contact_id) REFERENCES contacts(id) ON DELETE SET NULL,
                    FOREIGN KEY(campaign_id) REFERENCES email_campaigns(id) ON DELETE SET NULL
                )
                """
            )
            # Permanent DB-engine-level UNIQUE partial index prevents race-condition duplicate live sends!
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_live_sent_email
                ON email_send_history(normalized_email)
                WHERE send_mode = 'live' AND sent_status = 'Sent'
                """
            )
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_send_logs_live_sent
                ON send_logs(recipient_email)
                WHERE send_mode = 'live' AND status = 'Sent'
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_send_history_email_mode "
                "ON email_send_history(normalized_email, send_mode, sent_status);"
            )
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_contacts_normalized_email
                ON contacts(normalized_email)
                WHERE normalized_email != ''
                """
            )
            # Read-friendly hr_contacts view exposing unified schema name requested
            conn.execute("DROP VIEW IF EXISTS hr_contacts;")
            conn.execute(
                """
                CREATE VIEW hr_contacts AS
                SELECT id, company_name, hr_name, email, normalized_email, company_website,
                       job_role, notes, resume_path, resume_filename, resume_size,
                       resume_uploaded_at, status, approved, is_blocked, in_progress,
                       subject, body, body_html, gmail_message_id, sent_at, last_contacted,
                       error_message, attempt_count, created_at, updated_at
                FROM contacts
                """
            )
            # One-time safe backfill of legacy send_logs into permanent email_send_history
            conn.execute(
                """
                INSERT OR IGNORE INTO email_send_history (
                    contact_id, campaign_id, company_name, normalized_email, subject,
                    body, body_html, resume_filename, resume_path, send_mode,
                    sent_status, sent_timestamp, gmail_message_id, error_details, attempt_count
                )
                SELECT s.contact_id, s.campaign_id, s.company_name, LOWER(TRIM(s.recipient_email)),
                       s.subject, COALESCE(s.body, ''), COALESCE(s.body_html, ''),
                       COALESCE(s.resume_filename, ''), COALESCE(s.resume_path, ''),
                       s.send_mode, s.status, s.created_at,
                       COALESCE(s.gmail_message_id, ''), COALESCE(s.error_message, ''),
                       COALESCE(s.attempt_count, 1)
                FROM send_logs s
                WHERE NOT EXISTS (
                    SELECT 1 FROM email_send_history h
                    WHERE h.normalized_email = LOWER(TRIM(s.recipient_email))
                      AND h.send_mode = s.send_mode
                      AND h.sent_status = s.status
                      AND h.sent_timestamp = s.created_at
                )
                """
            )

    @staticmethod
    def _ensure_column(
        conn: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        existing = {
            row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    # ------------------------------------------------------------------
    # App State / Test Mode Gate
    # ------------------------------------------------------------------
    def set_state(self, key: str, value: str) -> None:
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, value, now),
            )

    def get_state(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_state WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row else default

    def record_test_send_success(self, recipient_email: str, message_id: str) -> None:
        self.set_state("test_verified_at", _now_iso())
        self.set_state("test_verified_email", recipient_email)
        self.set_state("test_verified_message_id", message_id)

    def get_test_verification_status(self) -> Dict[str, Any]:
        verified_at = self.get_state("test_verified_at")
        return {
            "verified": bool(verified_at),
            "verified_at": verified_at,
            "recipient_email": self.get_state("test_verified_email"),
            "message_id": self.get_state("test_verified_message_id"),
        }

    # ------------------------------------------------------------------
    # Contact Import & CRUD
    # ------------------------------------------------------------------
    def preview_import_dataframe(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Validate and classify rows from an imported CSV/Excel DataFrame."""
        if df is None or df.empty:
            raise ValueError("The uploaded file has no data rows.")

        columns = [str(c) for c in df.columns]
        company_col = _find_column(
            columns, ("company name", "company", "organization", "org")
        )
        email_col = _find_column(
            columns, ("hr email id", "hr email", "email id", "email address", "email")
        )

        if not company_col or not email_col:
            raise ValueError(
                "Could not find required columns. Expected 'Company Name' and 'HR Email ID'. "
                f"Found: {', '.join(columns)}"
            )

        existing_emails = self.get_all_emails()
        seen_in_file = set()

        valid_rows: List[Dict[str, str]] = []
        duplicate_rows: List[Dict[str, str]] = []
        invalid_rows: List[Dict[str, str]] = []

        for idx, row in df.iterrows():
            row_num = int(idx) + 2  # Excel/CSV 1-based line number including header
            company = str(row.get(company_col, "")).strip()
            raw_email = str(row.get(email_col, "")).strip()

            if not company and not raw_email:
                continue

            if not company:
                invalid_rows.append(
                    {
                        "Row": str(row_num),
                        "Company Name": "",
                        "HR Email ID": raw_email,
                        "Reason": "Missing Company Name.",
                    }
                )
                continue

            is_valid, normalized_email, err = validate_email_address(raw_email)
            if not is_valid:
                invalid_rows.append(
                    {
                        "Row": str(row_num),
                        "Company Name": company,
                        "HR Email ID": raw_email,
                        "Reason": err,
                    }
                )
                continue

            if normalized_email in seen_in_file:
                duplicate_rows.append(
                    {
                        "Row": str(row_num),
                        "Company Name": company,
                        "HR Email ID": normalized_email,
                        "Reason": "Duplicate email inside uploaded file.",
                    }
                )
                continue

            if normalized_email in existing_emails:
                duplicate_rows.append(
                    {
                        "Row": str(row_num),
                        "Company Name": company,
                        "HR Email ID": normalized_email,
                        "Reason": "Email already exists in database.",
                    }
                )
                seen_in_file.add(normalized_email)
                continue

            seen_in_file.add(normalized_email)
            valid_rows.append({"Company Name": company, "HR Email ID": normalized_email})

        return {
            "company_column": company_col,
            "email_column": email_col,
            "valid_rows": valid_rows,
            "duplicate_rows": duplicate_rows,
            "invalid_rows": invalid_rows,
        }

    def bulk_insert_contacts(
        self,
        rows: List[Dict[str, str]],
        default_resume: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, int]:
        """Insert validated contacts while enforcing DB-level uniqueness.

        If default_resume is provided, newly inserted contacts automatically
        receive that resume assignment.
        """
        inserted = 0
        skipped = 0
        now = _now_iso()
        r_path = (default_resume or {}).get("stored_path", "") if default_resume else ""
        r_name = (default_resume or {}).get("filename", "") if default_resume else ""
        r_size = int((default_resume or {}).get("size_bytes", 0) or 0) if default_resume else 0
        r_ts = now if r_path else ""
        with self._connect() as conn:
            for item in rows:
                company = str(item.get("Company Name", "")).strip()
                is_valid, normalized_email, _ = validate_email_address(
                    item.get("HR Email ID", "")
                )
                if not company or not is_valid:
                    skipped += 1
                    continue
                try:
                    conn.execute(
                        """
                        INSERT INTO contacts (
                            company_name, email, normalized_email, resume_path, resume_filename,
                            resume_size, resume_uploaded_at, status, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
                        """,
                        (
                            company,
                            normalized_email,
                            normalized_email,
                            r_path,
                            r_name,
                            r_size,
                            r_ts,
                            now,
                            now,
                        ),
                    )
                    inserted += 1
                except sqlite3.IntegrityError:
                    skipped += 1
        return {"inserted": inserted, "skipped": skipped}

    def add_contact(
        self,
        company_name: str,
        raw_email: str,
        hr_name: str = "",
        notes: str = "",
        resume_path: str = "",
        resume_filename: str = "",
        company_website: str = "",
        job_role: str = "",
        resume_size: int = 0,
        resume_uploaded_at: str = "",
    ) -> int:
        company = (company_name or "").strip()
        if not company:
            raise ValueError("Company Name is required.")
        is_valid, normalized_email, err = validate_email_address(raw_email)
        if not is_valid:
            raise ValueError(f"Invalid email address: {err}")

        now = _now_iso()
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO contacts (
                        company_name, email, normalized_email, hr_name, company_website,
                        job_role, notes, resume_path, resume_filename, resume_size,
                        resume_uploaded_at, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
                    """,
                    (
                        company,
                        normalized_email,
                        normalized_email,
                        (hr_name or "").strip(),
                        (company_website or "").strip(),
                        (job_role or "").strip(),
                        (notes or "").strip(),
                        (resume_path or "").strip(),
                        (resume_filename or "").strip(),
                        int(resume_size or 0),
                        (resume_uploaded_at or "").strip(),
                        now,
                        now,
                    ),
                )
                return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Contact '{normalized_email}' already exists in the database."
            ) from exc

    def update_contact(
        self,
        contact_id: int,
        company_name: str,
        raw_email: str,
        hr_name: Optional[str] = None,
        notes: Optional[str] = None,
        company_website: Optional[str] = None,
        job_role: Optional[str] = None,
    ) -> None:
        company = (company_name or "").strip()
        if not company:
            raise ValueError("Company Name is required.")
        is_valid, normalized_email, err = validate_email_address(raw_email)
        if not is_valid:
            raise ValueError(f"Invalid email address: {err}")

        existing = self.get_contact_by_id(contact_id)
        if not existing:
            raise ValueError("Contact not found.")
        if existing["status"] == "Sent":
            raise ValueError("Cannot edit a contact after the email has already been sent.")

        new_hr_name = (existing.get("hr_name") or "") if hr_name is None else hr_name.strip()
        new_notes = (existing.get("notes") or "") if notes is None else notes.strip()
        new_website = (existing.get("company_website") or "") if company_website is None else company_website.strip()
        new_role = (existing.get("job_role") or "") if job_role is None else job_role.strip()
        now = _now_iso()
        try:
            with self._connect() as conn:
                email_changed = existing["email"].lower() != normalized_email.lower()
                approved_val = 0 if email_changed else existing["approved"]
                conn.execute(
                    """
                    UPDATE contacts
                    SET company_name = ?, email = ?, normalized_email = ?, hr_name = ?,
                        company_website = ?, job_role = ?, notes = ?, approved = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        company,
                        normalized_email,
                        normalized_email,
                        new_hr_name,
                        new_website,
                        new_role,
                        new_notes,
                        approved_val,
                        now,
                        contact_id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Another contact already uses '{normalized_email}'."
            ) from exc

    def set_contact_blocked(self, contact_id: int, blocked: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE contacts SET is_blocked = ?, approved = CASE WHEN ? = 1 THEN 0 ELSE approved END, updated_at = ? WHERE id = ?",
                (1 if blocked else 0, 1 if blocked else 0, _now_iso(), contact_id),
            )

    def set_contact_resume(
        self,
        contact_id: int,
        resume_path: str,
        resume_filename: str,
        resume_size: int = 0,
        resume_uploaded_at: str = "",
        sha256_prefix: str = "",
    ) -> None:
        now = _now_iso()
        uploaded_ts = (resume_uploaded_at or now) if resume_path else ""
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE contacts
                SET resume_path = ?, resume_filename = ?, resume_size = ?,
                    resume_uploaded_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    (resume_path or "").strip(),
                    (resume_filename or "").strip(),
                    int(resume_size or 0) if resume_path else 0,
                    uploaded_ts,
                    now,
                    contact_id,
                ),
            )
            if resume_path:
                conn.execute(
                    """
                    INSERT INTO resume_files (
                        contact_id, display_name, category, filename, stored_path,
                        file_size, sha256_prefix, is_default, uploaded_at
                    ) VALUES (?, ?, 'Custom', ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        contact_id,
                        (resume_filename or "").strip(),
                        (resume_filename or "").strip(),
                        (resume_path or "").strip(),
                        int(resume_size or 0),
                        (sha256_prefix or "").strip(),
                        uploaded_ts,
                    ),
                )

    def bulk_assign_resume(
        self,
        contact_ids: List[int],
        resume_path: str,
        resume_filename: str,
        resume_size: int = 0,
        resume_uploaded_at: str = "",
        sha256_prefix: str = "",
        only_unassigned: bool = False,
    ) -> int:
        """Assign a resume PDF to multiple contacts in SQLite.

        When only_unassigned=True, existing PDF assignments are preserved untouched.
        """
        if not contact_ids:
            return 0
        now = _now_iso()
        uploaded_ts = (resume_uploaded_at or now) if resume_path else ""
        placeholders = ",".join("?" for _ in contact_ids)
        extra_guard = (
            " AND (resume_path IS NULL OR TRIM(resume_path) = '')"
            if only_unassigned
            else ""
        )
        params: List[Any] = [
            (resume_path or "").strip(),
            (resume_filename or "").strip(),
            int(resume_size or 0) if resume_path else 0,
            uploaded_ts,
            now,
            *contact_ids,
        ]
        with self._connect() as conn:
            # Find which contact IDs will actually be updated for resume_files audit rows
            affected = [
                row["id"]
                for row in conn.execute(
                    f"SELECT id FROM contacts WHERE id IN ({placeholders}){extra_guard}",
                    contact_ids,
                ).fetchall()
            ]
            cur = conn.execute(
                f"""
                UPDATE contacts
                SET resume_path = ?, resume_filename = ?, resume_size = ?,
                    resume_uploaded_at = ?, updated_at = ?
                WHERE id IN ({placeholders}){extra_guard}
                """,
                params,
            )
            if resume_path and affected:
                for cid in affected:
                    conn.execute(
                        """
                        INSERT INTO resume_files (
                            contact_id, display_name, category, filename, stored_path,
                            file_size, sha256_prefix, is_default, uploaded_at
                        ) VALUES (?, ?, 'Bulk Assigned', ?, ?, ?, ?, 0, ?)
                        """,
                        (
                            cid,
                            (resume_filename or "").strip(),
                            (resume_filename or "").strip(),
                            (resume_path or "").strip(),
                            int(resume_size or 0),
                            (sha256_prefix or "").strip(),
                            uploaded_ts,
                        ),
                    )
            return int(cur.rowcount)

    def delete_contact(self, contact_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))

    def get_all_emails(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT email FROM contacts").fetchall()
        return {row["email"].lower() for row in rows}

    def get_contacts(
        self,
        statuses: Optional[List[str]] = None,
        approved_only: bool = False,
        search: str = "",
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM contacts WHERE 1=1"
        params: List[Any] = []
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            query += f" AND status IN ({placeholders})"
            params.extend(statuses)
        if approved_only:
            query += " AND approved = 1"
        if search.strip():
            like = f"%{search.strip()}%"
            query += " AND (company_name LIKE ? OR email LIKE ?)"
            params.extend([like, like])
        query += " ORDER BY id ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_contact_by_id(self, contact_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM contacts WHERE id = ?", (contact_id,)
            ).fetchone()
        return dict(row) if row else None

    def sync_contacts_csv(self, csv_path: Path) -> None:
        """Keep contacts/hr_contacts.csv synchronized with current database contacts."""
        contacts = self.get_contacts()
        df = pd.DataFrame(
            [
                {"Company Name": c["company_name"], "HR Email ID": c["email"]}
                for c in contacts
            ],
            columns=["Company Name", "HR Email ID"],
        )
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv_path, index=False, encoding="utf-8")

    # ------------------------------------------------------------------
    # Preview, Drafts & Explicit Approval
    # ------------------------------------------------------------------
    def save_draft_and_approval(
        self,
        contact_id: int,
        subject: str,
        body: str,
        resume_filename: str,
        approved: bool,
        body_html: str = "",
    ) -> None:
        contact = self.get_contact_by_id(contact_id)
        if not contact:
            raise ValueError("Contact not found.")
        if contact["status"] == "Sent":
            raise ValueError("This email has already been sent and cannot be modified.")
        if approved and (not subject.strip() or not body.strip()):
            raise ValueError("Subject and email body are required before approval.")

        new_status = "Draft" if contact["status"] in ("Pending", "Draft", "Failed") else contact["status"]
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE contacts
                SET subject = ?,
                    body = ?,
                    body_html = ?,
                    resume_filename = ?,
                    status = ?,
                    approved = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    subject.strip(),
                    body.strip(),
                    body_html.strip(),
                    resume_filename.strip(),
                    new_status,
                    1 if approved else 0,
                    now,
                    contact_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO email_drafts (
                    contact_id, subject, body, body_html, resume_filename,
                    resume_path, approved, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(contact_id) DO UPDATE SET
                    subject = excluded.subject,
                    body = excluded.body,
                    body_html = excluded.body_html,
                    resume_filename = excluded.resume_filename,
                    resume_path = excluded.resume_path,
                    approved = excluded.approved,
                    updated_at = excluded.updated_at
                """,
                (
                    contact_id,
                    subject.strip(),
                    body.strip(),
                    body_html.strip(),
                    resume_filename.strip(),
                    (contact.get("resume_path") or "").strip(),
                    1 if approved else 0,
                    now,
                ),
            )

    def bulk_delete_contacts(self, contact_ids: List[int]) -> int:
        if not contact_ids:
            return 0
        placeholders = ",".join("?" for _ in contact_ids)
        with self._connect() as conn:
            cur = conn.execute(
                f"DELETE FROM contacts WHERE id IN ({placeholders})", contact_ids
            )
            return int(cur.rowcount)

    def get_distinct_companies(self) -> List[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT company_name FROM contacts ORDER BY company_name COLLATE NOCASE ASC"
            ).fetchall()
        return [row["company_name"] for row in rows if row["company_name"]]

    # ------------------------------------------------------------------
    # Email Templates
    # ------------------------------------------------------------------
    def save_email_template(
        self, name: str, subject: str, body: str, is_default: bool = True
    ) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Template name is required.")
        if not subject.strip() or not body.strip():
            raise ValueError("Template subject and body are required.")
        now = _now_iso()
        with self._connect() as conn:
            if is_default:
                conn.execute("UPDATE email_templates SET is_default = 0")
            conn.execute(
                """
                INSERT INTO email_templates (name, subject, body, is_default, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    subject = excluded.subject,
                    body = excluded.body,
                    is_default = excluded.is_default,
                    updated_at = excluded.updated_at
                """,
                (clean_name, subject.strip(), body.strip(), 1 if is_default else 0, now, now),
            )
            row = conn.execute(
                "SELECT id FROM email_templates WHERE name = ?", (clean_name,)
            ).fetchone()
        return int(row["id"])

    def get_email_templates(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM email_templates ORDER BY is_default DESC, updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_default_template(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM email_templates WHERE is_default = 1 ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def delete_email_template(self, template_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM email_templates WHERE id = ?", (template_id,))

    # ------------------------------------------------------------------
    # Resume Library
    # ------------------------------------------------------------------
    def upsert_library_resume(
        self,
        display_name: str,
        category: str,
        filename: str,
        stored_path: str,
        file_size: int,
        sha256_prefix: str,
        is_default: bool = False,
    ) -> int:
        now = _now_iso()
        with self._connect() as conn:
            if is_default:
                conn.execute("UPDATE resume_library SET is_default = 0")
            conn.execute(
                """
                INSERT INTO resume_library (
                    display_name, category, filename, stored_path, file_size,
                    sha256_prefix, is_default, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(filename) DO UPDATE SET
                    display_name = excluded.display_name,
                    category = excluded.category,
                    stored_path = excluded.stored_path,
                    file_size = excluded.file_size,
                    sha256_prefix = excluded.sha256_prefix,
                    is_default = CASE WHEN excluded.is_default = 1 THEN 1 ELSE resume_library.is_default END,
                    updated_at = excluded.updated_at
                """,
                (
                    display_name.strip(),
                    (category or "General").strip(),
                    filename.strip(),
                    stored_path.strip(),
                    int(file_size),
                    sha256_prefix.strip(),
                    1 if is_default else 0,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT id FROM resume_library WHERE filename = ?", (filename.strip(),)
            ).fetchone()
        return int(row["id"])

    def get_library_resumes(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM resume_library ORDER BY is_default DESC, updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_library_resume_by_id(self, resume_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM resume_library WHERE id = ?", (resume_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_default_library_resume(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM resume_library WHERE is_default = 1 ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def set_default_library_resume(self, resume_id: int) -> None:
        now = _now_iso()
        with self._connect() as conn:
            conn.execute("UPDATE resume_library SET is_default = 0")
            conn.execute(
                "UPDATE resume_library SET is_default = 1, updated_at = ? WHERE id = ?",
                (now, resume_id),
            )

    def delete_library_resume(
        self, resume_id: int, clear_contacts_matching_path: str = ""
    ) -> None:
        with self._connect() as conn:
            if clear_contacts_matching_path:
                conn.execute(
                    "UPDATE contacts SET resume_path = '', resume_filename = '', updated_at = ? "
                    "WHERE resume_path = ?",
                    (_now_iso(), clear_contacts_matching_path),
                )
            conn.execute("DELETE FROM resume_library WHERE id = ?", (resume_id,))

    def revoke_approval(self, contact_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE contacts SET approved = 0, updated_at = ? WHERE id = ? AND status != 'Sent'",
                (_now_iso(), contact_id),
            )

    def reset_failed_contact_to_draft(self, contact_id: int) -> None:
        """Allow explicit user-triggered re-queuing of a Failed contact (never Sent)."""
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE contacts
                SET status = 'Draft', approved = 0, error_message = '', updated_at = ?
                WHERE id = ? AND status = 'Failed'
                """,
                (_now_iso(), contact_id),
            )

    # ------------------------------------------------------------------
    # Send Tracking, Atomic Duplicate Prevention & Campaigns
    # ------------------------------------------------------------------
    def has_been_sent(self, email: str, contact_id: Optional[int] = None) -> bool:
        """Permanent backend guard checking BOTH contact_id and normalized email."""
        _, normalized, _ = validate_email_address(email)
        with self._connect() as conn:
            if contact_id is not None:
                c_id_row = conn.execute(
                    "SELECT 1 FROM email_send_history WHERE contact_id = ? AND send_mode = 'live' AND sent_status = 'Sent' LIMIT 1",
                    (contact_id,),
                ).fetchone()
                if c_id_row:
                    return True
            if normalized:
                h_row = conn.execute(
                    """
                    SELECT 1 FROM email_send_history
                    WHERE normalized_email = ? COLLATE NOCASE AND send_mode = 'live' AND sent_status = 'Sent'
                    LIMIT 1
                    """,
                    (normalized,),
                ).fetchone()
                if h_row:
                    return True
                l_row = conn.execute(
                    """
                    SELECT 1 FROM send_logs
                    WHERE recipient_email = ? COLLATE NOCASE AND send_mode = 'live' AND status = 'Sent'
                    LIMIT 1
                    """,
                    (normalized,),
                ).fetchone()
                if l_row:
                    return True
                c_row = conn.execute(
                    "SELECT 1 FROM contacts WHERE LOWER(TRIM(email)) = ? AND status = 'Sent' LIMIT 1",
                    (normalized,),
                ).fetchone()
                if c_row:
                    return True
            return False

    def acquire_send_lock(self, contact_id: int) -> Tuple[bool, str]:
        """Atomically lock a contact for live sending using BEGIN IMMEDIATE transaction.

        Prevents race-condition duplicate sends during simultaneous requests.
        """
        conn = sqlite3.connect(str(self.db_path), timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM contacts WHERE id = ?", (contact_id,)
            ).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return False, "Contact not found."

            norm_email = str(row["normalized_email"] or row["email"]).strip().lower()
            already = conn.execute(
                """
                SELECT 1 FROM email_send_history
                WHERE (contact_id = ? OR normalized_email = ? COLLATE NOCASE)
                  AND send_mode = 'live' AND sent_status = 'Sent'
                LIMIT 1
                """,
                (contact_id, norm_email),
            ).fetchone()
            if already or row["status"] == "Sent":
                conn.execute("ROLLBACK")
                return False, "Already Sent – Duplicate Sending Blocked"

            if row["is_blocked"]:
                conn.execute("ROLLBACK")
                return False, "Contact is blocked or opted out."

            if row["in_progress"]:
                conn.execute("ROLLBACK")
                return False, "Email is currently being processed."

            conn.execute(
                "UPDATE contacts SET in_progress = 1, updated_at = ? WHERE id = ?",
                (_now_iso(), contact_id),
            )
            conn.execute("COMMIT")
            return True, ""
        except sqlite3.Error as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return False, f"Database lock error: {exc}"
        finally:
            conn.close()

    def release_send_lock(self, contact_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE contacts SET in_progress = 0, updated_at = ? WHERE id = ?",
                (_now_iso(), contact_id),
            )

    def create_campaign(
        self,
        name: str,
        mode: str,
        total_selected: int,
        eligible_count: int,
        already_sent_count: int,
        missing_pdf_count: int,
    ) -> int:
        now = _now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO email_campaigns (
                    name, mode, total_selected, eligible_count, already_sent_count,
                    missing_pdf_count, sent_count, failed_count, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 'running', ?, ?)
                """,
                (
                    name,
                    mode,
                    int(total_selected),
                    int(eligible_count),
                    int(already_sent_count),
                    int(missing_pdf_count),
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def update_campaign_progress(
        self, campaign_id: int, sent_count: int, failed_count: int, status: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE email_campaigns
                SET sent_count = ?, failed_count = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (int(sent_count), int(failed_count), status, _now_iso(), campaign_id),
            )

    def get_campaigns(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM email_campaigns ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_send_result(
        self,
        contact_id: Optional[int],
        company_name: str,
        recipient_email: str,
        subject: str,
        resume_filename: str,
        send_mode: str,
        success: bool,
        gmail_message_id: str = "",
        error_message: str = "",
        attempts: int = 1,
        body: str = "",
        body_html: str = "",
        resume_path: str = "",
        campaign_id: Optional[int] = None,
    ) -> None:
        now = _now_iso()
        norm_email = recipient_email.strip().lower()
        status = "Sent" if success else "Failed"
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO send_logs (
                        contact_id, campaign_id, company_name, recipient_email, subject, body,
                        body_html, resume_filename, resume_path, send_mode, status,
                        gmail_message_id, error_message, attempt_count, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        contact_id,
                        campaign_id,
                        company_name,
                        norm_email,
                        subject,
                        body,
                        body_html,
                        resume_filename,
                        (resume_path or "").strip(),
                        send_mode,
                        status,
                        gmail_message_id,
                        error_message,
                        attempts,
                        now,
                    ),
                )
            except sqlite3.IntegrityError:
                # Duplicate live Sent row blocked permanently by UNIQUE partial index
                pass

            try:
                conn.execute(
                    """
                    INSERT INTO email_send_history (
                        contact_id, campaign_id, company_name, normalized_email, subject, body,
                        body_html, resume_filename, resume_path, send_mode, sent_status,
                        sent_timestamp, gmail_message_id, error_details, attempt_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        contact_id,
                        campaign_id,
                        company_name,
                        norm_email,
                        subject,
                        body,
                        body_html,
                        resume_filename,
                        (resume_path or "").strip(),
                        send_mode,
                        status,
                        now,
                        gmail_message_id,
                        error_message,
                        attempts,
                    ),
                )
            except sqlite3.IntegrityError:
                # Duplicate live Sent row blocked permanently by UNIQUE partial index
                pass

            if send_mode == "live" and contact_id is not None:
                if success:
                    conn.execute(
                        """
                        UPDATE contacts
                        SET status = 'Sent',
                            gmail_message_id = ?,
                            sent_at = ?,
                            last_contacted = ?,
                            subject = COALESCE(NULLIF(?, ''), subject),
                            body = COALESCE(NULLIF(?, ''), body),
                            body_html = COALESCE(NULLIF(?, ''), body_html),
                            error_message = '',
                            attempt_count = attempt_count + ?,
                            resume_filename = ?,
                            approved = 0,
                            in_progress = 0,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            gmail_message_id,
                            now,
                            now,
                            subject,
                            body,
                            body_html,
                            attempts,
                            resume_filename,
                            now,
                            contact_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE contacts
                        SET status = 'Failed',
                            error_message = ?,
                            last_contacted = ?,
                            attempt_count = attempt_count + ?,
                            approved = 0,
                            in_progress = 0,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (error_message, now, attempts, now, contact_id),
                    )

    def get_permanent_send_history(
        self,
        search: str = "",
        status_filter: str = "",
        date_from: str = "",
        date_to: str = "",
        include_test: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query permanent immutable email_send_history ledger."""
        query = "SELECT * FROM email_send_history WHERE 1=1"
        params: List[Any] = []
        if not include_test:
            query += " AND send_mode = 'live'"
        if status_filter and status_filter != "All":
            query += " AND sent_status = ?"
            params.append(status_filter)
        if search.strip():
            like = f"%{search.strip()}%"
            query += " AND (company_name LIKE ? OR normalized_email LIKE ? OR subject LIKE ?)"
            params.extend([like, like, like])
        if date_from:
            query += " AND substr(sent_timestamp, 1, 10) >= ?"
            params.append(date_from)
        if date_to:
            query += " AND substr(sent_timestamp, 1, 10) <= ?"
            params.append(date_to)
        query += " ORDER BY id DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_sent_email_history(
        self,
        search: str = "",
        date_from: str = "",
        date_to: str = "",
        include_test: bool = False,
    ) -> List[Dict[str, Any]]:
        """Return actual sent email snapshots from send_logs (exact sent subject & body)."""
        query = "SELECT * FROM send_logs WHERE status = 'Sent'"
        params: List[Any] = []
        if not include_test:
            query += " AND send_mode = 'live'"
        if search.strip():
            like = f"%{search.strip()}%"
            query += " AND (company_name LIKE ? OR recipient_email LIKE ? OR subject LIKE ?)"
            params.extend([like, like, like])
        if date_from:
            query += " AND substr(created_at, 1, 10) >= ?"
            params.append(date_from)
        if date_to:
            query += " AND substr(created_at, 1, 10) <= ?"
            params.append(date_to)
        query += " ORDER BY id DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_analytics_data(self) -> Dict[str, Any]:
        """Return strictly factual analytics derived from SQLite records."""
        metrics = self.get_dashboard_metrics()
        with self._connect() as conn:
            daily_rows = conn.execute(
                """
                SELECT substr(created_at, 1, 10) AS send_date,
                       status,
                       COUNT(*) AS cnt
                FROM send_logs
                WHERE send_mode = 'live'
                GROUP BY send_date, status
                ORDER BY send_date ASC
                """
            ).fetchall()
            company_rows = conn.execute(
                """
                SELECT company_name,
                       SUM(CASE WHEN status = 'Sent' THEN 1 ELSE 0 END) AS sent_count,
                       SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
                       SUM(CASE WHEN status = 'Draft' THEN 1 ELSE 0 END) AS draft_count,
                       SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
                       COUNT(*) AS total_count
                FROM contacts
                GROUP BY company_name
                ORDER BY total_count DESC, company_name COLLATE NOCASE ASC
                LIMIT 25
                """
            ).fetchall()
        return {
            "metrics": metrics,
            "daily_activity": [dict(r) for r in daily_rows],
            "company_breakdown": [dict(r) for r in company_rows],
        }

    def get_send_logs(self, limit: int = 500) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM send_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_live_sent_today_count(self) -> int:
        prefix = f"{_today_prefix()}%"
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM send_logs
                WHERE send_mode = 'live' AND status = 'Sent' AND created_at LIKE ?
                """,
                (prefix,),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    # ------------------------------------------------------------------
    # Dashboard Metrics & Excel Export
    # ------------------------------------------------------------------
    def get_dashboard_metrics(self) -> Dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM contacts GROUP BY status"
            ).fetchall()
            counts = {s: 0 for s in VALID_STATUSES}
            for row in rows:
                counts[row["status"]] = int(row["cnt"])

            approved_ready = conn.execute(
                "SELECT COUNT(*) AS cnt FROM contacts WHERE approved = 1 AND status != 'Sent'"
            ).fetchone()["cnt"]

        total = sum(counts.values())
        remaining = total - counts["Sent"]
        return {
            "total": total,
            "pending": counts["Pending"],
            "draft": counts["Draft"],
            "sent": counts["Sent"],
            "failed": counts["Failed"],
            "remaining": remaining,
            "approved_ready": int(approved_ready),
            "sent_today": self.get_live_sent_today_count(),
        }

    def export_status_report_bytes(self) -> bytes:
        """Export complete HR email tracker and send logs into a styled Excel workbook."""
        contacts = self.get_contacts()
        logs = self.get_send_logs(limit=5000)

        status_df = pd.DataFrame(
            [
                {
                    "ID": c["id"],
                    "Company Name": _safe_excel_value(c["company_name"]),
                    "HR Email ID": _safe_excel_value(c["email"]),
                    "Status": c["status"],
                    "Approved": "Yes" if c["approved"] else "No",
                    "Subject": _safe_excel_value(c["subject"]),
                    "Resume Filename": _safe_excel_value(c["resume_filename"]),
                    "Sent At": c["sent_at"],
                    "Attempts": c["attempt_count"],
                    "Gmail Message ID": _safe_excel_value(c["gmail_message_id"]),
                    "Error Message": _safe_excel_value(c["error_message"]),
                    "Updated At": c["updated_at"],
                }
                for c in contacts
            ],
            columns=[
                "ID",
                "Company Name",
                "HR Email ID",
                "Status",
                "Approved",
                "Subject",
                "Resume Filename",
                "Sent At",
                "Attempts",
                "Gmail Message ID",
                "Error Message",
                "Updated At",
            ],
        )

        logs_df = pd.DataFrame(
            [
                {
                    "Log ID": l["id"],
                    "Mode": l["send_mode"],
                    "Company Name": _safe_excel_value(l["company_name"]),
                    "Recipient Email": _safe_excel_value(l["recipient_email"]),
                    "Status": l["status"],
                    "Subject": _safe_excel_value(l["subject"]),
                    "Resume Filename": _safe_excel_value(l["resume_filename"]),
                    "Attempts": l["attempt_count"],
                    "Gmail Message ID": _safe_excel_value(l["gmail_message_id"]),
                    "Error Message": _safe_excel_value(l["error_message"]),
                    "Timestamp": l["created_at"],
                }
                for l in logs
            ],
            columns=[
                "Log ID",
                "Mode",
                "Company Name",
                "Recipient Email",
                "Status",
                "Subject",
                "Resume Filename",
                "Attempts",
                "Gmail Message ID",
                "Error Message",
                "Timestamp",
            ],
        )

        buffer = io.BytesIO()
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        status_colors = {
            "Sent": "D9EAD3",
            "Failed": "F4CCCC",
            "Draft": "FFF2CC",
            "Pending": "E8EEF5",
        }

        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            status_df.to_excel(writer, sheet_name="HR Email Status", index=False)
            logs_df.to_excel(writer, sheet_name="Send Logs", index=False)

            for sheet_name in ("HR Email Status", "Send Logs"):
                ws = writer.sheets[sheet_name]
                ws.freeze_panes = "A2"
                ws.auto_filter.ref = ws.dimensions

                for col_idx in range(1, ws.max_column + 1):
                    cell = ws.cell(row=1, column=col_idx)
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = Alignment(horizontal="left", vertical="center")

                    max_len = len(str(cell.value or ""))
                    for row_idx in range(2, min(ws.max_row + 1, 200)):
                        val = ws.cell(row=row_idx, column=col_idx).value
                        if val is not None:
                            max_len = max(max_len, min(len(str(val)), 50))
                    ws.column_dimensions[get_column_letter(col_idx)].width = max(12, max_len + 3)

                if sheet_name == "HR Email Status":
                    status_col_idx = 4
                    for row_idx in range(2, ws.max_row + 1):
                        sc = ws.cell(row=row_idx, column=status_col_idx)
                        color = status_colors.get(str(sc.value or ""), None)
                        if color:
                            sc.fill = PatternFill(
                                start_color=color, end_color=color, fill_type="solid"
                            )

        return buffer.getvalue()
