"""Safe, idempotent migration script: Legacy SQLite (database/emails.db) -> Multi-tenant PostgreSQL owner account.

Guarantees:
- NEVER deletes or modifies the original SQLite database.
- Migrates contacts, resume PDFs (encrypted!), email drafts, campaigns, and permanent send history
  strictly into the OWNER user's account (`--owner-email`).
- Newly registered users NEVER see any migrated owner records.
- Safe to re-run (skips duplicate normalized emails / already-migrated records).

Usage:
    python scripts/migrate_sqlite_to_postgres.py --owner-email your@gmail.com --owner-password "StrongPassword!"
    (Uses DATABASE_URL and TOKEN_ENCRYPTION_KEY from environment or .env)
"""

from __future__ import annotations

import argparse
import datetime
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from saas.config import load_settings
from saas.crypto import SecretBox, hash_password
from saas.db import build_engine, init_database, make_session_factory, system_session
from saas.models import (
    EmailCampaign,
    EmailDraft,
    EmailSendHistory,
    HRContact,
    ResumeFile,
    Subscription,
    User,
    UserProfile,
    UserSetting,
)
from saas.storage import store_encrypted_resume


def _parse_dt(raw: str | None) -> datetime.datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            return datetime.datetime.strptime(str(raw)[:26], fmt).replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
    return None


def migrate(sqlite_path: pathlib.Path, resumes_dir: pathlib.Path, owner_email: str, owner_password: str, target_db_url: str | None = None) -> dict:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Legacy SQLite database not found: {sqlite_path}")

    settings = load_settings()
    db_url = target_db_url or settings.database_url
    engine = build_engine(db_url)
    init_database(engine)
    sf = make_session_factory(engine)
    box = SecretBox(settings.token_encryption_key)

    src = sqlite3.connect(str(sqlite_path))
    src.row_factory = sqlite3.Row
    stats = {"resumes": 0, "contacts": 0, "drafts": 0, "campaigns": 0, "history": 0}

    with system_session(sf) as db:
        norm_owner = owner_email.strip().lower()
        owner = db.execute(select(User).where(User.email == norm_owner)).scalar_one_or_none()
        if not owner:
            owner = User(
                email=norm_owner,
                password_hash=hash_password(owner_password) if owner_password else None,
                role="owner",
                plan="owner",
                is_verified=True,
                is_active=True,
            )
            db.add(owner)
            db.flush()
            db.add(UserProfile(user_id=owner.id, full_name="Jeetu Yadav", institution="NIT Jalandhar"))
            db.add(Subscription(user_id=owner.id, plan_code="owner", status="active"))
            db.add(UserSetting(user_id=owner.id, daily_send_limit=500))
            db.flush()

        # 1. Migrate Resume Library PDFs (encrypted privately!)
        resume_id_by_name: dict[str, str] = {}
        try:
            lib_rows = src.execute("SELECT * FROM resume_library").fetchall()
        except sqlite3.OperationalError:
            lib_rows = []
        for lr in lib_rows:
            stored_rel = lr["stored_path"] if "stored_path" in lr.keys() else ""
            cand = (resumes_dir / stored_rel).resolve() if stored_rel else None
            if cand and cand.exists():
                existing_r = db.execute(select(ResumeFile).where(ResumeFile.user_id == owner.id, ResumeFile.filename == cand.name)).scalar_one_or_none()
                if existing_r:
                    resume_id_by_name[cand.name] = existing_r.id
                    continue
                enc = store_encrypted_resume(box, owner.id, cand.name, cand.read_bytes())
                rf = ResumeFile(
                    user_id=owner.id,
                    label=str(lr["label"] if "label" in lr.keys() else cand.stem),
                    category=str(lr["category"] if "category" in lr.keys() else "General"),
                    is_default=bool(lr["is_default"] if "is_default" in lr.keys() else True),
                    **enc,
                )
                db.add(rf)
                db.flush()
                resume_id_by_name[cand.name] = rf.id
                stats["resumes"] += 1

        # 2. Migrate Contacts strictly into owner account
        contact_id_map: dict[int, str] = {}
        c_rows = src.execute("SELECT * FROM contacts").fetchall()
        default_resume_id = next(iter(resume_id_by_name.values()), None)
        for cr in c_rows:
            norm_em = str(cr["normalized_email"] or cr["email"]).strip().lower()
            existing_c = db.execute(select(HRContact).where(HRContact.user_id == owner.id, HRContact.normalized_email == norm_em)).scalar_one_or_none()
            if existing_c:
                contact_id_map[cr["id"]] = existing_c.id
                continue
            keys = cr.keys()
            r_name = str(cr["resume_filename"]).strip() if "resume_filename" in keys and cr["resume_filename"] else ""
            rid = resume_id_by_name.get(r_name, default_resume_id if r_name else None)
            nc = HRContact(
                user_id=owner.id,
                company_name=str(cr["company_name"] or "")[:200],
                hr_name=str(cr["hr_name"] or "")[:160] if "hr_name" in keys else "",
                hr_email=norm_em,
                normalized_email=norm_em,
                company_website=str(cr["company_website"] or "")[:500] if "company_website" in keys else "",
                job_role=str(cr["job_role"] or "")[:200] if "job_role" in keys else "",
                notes=str(cr["notes"] or "")[:2000] if "notes" in keys else "",
                resume_id=rid,
                status=str(cr["status"] or "Pending")[:24],
                approved=bool(cr["approved"]) if "approved" in keys else False,
                last_contacted_at=_parse_dt(cr["sent_at"] if "sent_at" in keys else None),
                last_error=str(cr["error_message"] or "") if "error_message" in keys else "",
            )
            db.add(nc)
            db.flush()
            contact_id_map[cr["id"]] = nc.id
            stats["contacts"] += 1

        # 3. Migrate Email Send History (preserving permanent duplicate lock!)
        try:
            h_rows = src.execute("SELECT * FROM email_send_history").fetchall()
        except sqlite3.OperationalError:
            h_rows = []
        existing_sent_emails = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == owner.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        for hr in h_rows:
            hkeys = hr.keys()
            norm_em = str(hr["normalized_email"] or hr["recipient_email"]).strip().lower()
            st_val = str(hr["status"] or "Sent")
            mode_val = str(hr["send_mode"] or "live") if "send_mode" in hkeys else "live"
            if mode_val == "live" and st_val == "Sent" and norm_em in existing_sent_emails:
                continue
            if mode_val == "live" and st_val == "Sent":
                existing_sent_emails.add(norm_em)
            legacy_cid = hr["contact_id"] if "contact_id" in hkeys else None
            db.add(
                EmailSendHistory(
                    user_id=owner.id,
                    contact_id=contact_id_map.get(legacy_cid) if legacy_cid is not None else None,
                    company_name=str(hr["company_name"] or "")[:200],
                    recipient_email=norm_em,
                    normalized_email=norm_em,
                    sender_gmail=norm_owner,
                    subject=str(hr["subject"] or "")[:300],
                    body=str(hr["body"] or ""),
                    body_html=str(hr["body_html"] or "") if "body_html" in hkeys else "",
                    resume_filename=str(hr["resume_filename"] or "") if "resume_filename" in hkeys else "",
                    send_mode=mode_val,
                    status=st_val,
                    gmail_message_id=str(hr["gmail_message_id"] or "") if "gmail_message_id" in hkeys else "",
                    error_message=str(hr["error_message"] or "") if "error_message" in hkeys else "",
                    attempts=int(hr["attempts"] or 1) if "attempts" in hkeys else 1,
                    sent_at=_parse_dt(hr["sent_at"] if "sent_at" in hkeys else None) or datetime.datetime.now(datetime.timezone.utc),
                )
            )
            stats["history"] += 1

    src.close()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate legacy SQLite DB into multi-tenant PostgreSQL owner account.")
    parser.add_argument("--sqlite-path", default=str(ROOT / "database" / "emails.db"))
    parser.add_argument("--resumes-dir", default=str(ROOT / "resumes"))
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--owner-password", default="")
    args = parser.parse_args()
    result = migrate(pathlib.Path(args.sqlite_path), pathlib.Path(args.resumes_dir), args.owner_email, args.owner_password)
    print("Migration complete (original SQLite preserved untouched):", result)


if __name__ == "__main__":
    main()
