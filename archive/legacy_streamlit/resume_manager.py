"""Secure resume file management, path-traversal protection, and per-contact resolution."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import AppConfig
from database import EmailDatabase
from email_sender import validate_resume_pdf

MAX_RESUME_BYTES = 20 * 1024 * 1024  # 20 MB Gmail safety cap


def sanitize_pdf_filename(raw_name: str) -> str:
    """Strip directory traversal components and sanitize PDF filename safely."""
    base = Path(str(raw_name or "")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not cleaned:
        cleaned = "Resume.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return cleaned


def validate_uploaded_pdf_bytes(raw_bytes: bytes, raw_name: str) -> Tuple[bool, str, str, int, str]:
    """Validate uploaded PDF bytes strictly.

    Returns (is_valid, error_message, safe_filename, size_bytes, sha256_prefix).
    """
    if not raw_bytes:
        return False, "Uploaded file is empty.", "", 0, ""
    safe_name = sanitize_pdf_filename(raw_name)
    if not str(raw_name or "").lower().endswith(".pdf"):
        return False, "Only PDF files (.pdf) are allowed.", safe_name, len(raw_bytes), ""
    if not raw_bytes.startswith(b"%PDF-"):
        return False, "File does not appear to be a genuine PDF document (missing %PDF- header).", safe_name, len(raw_bytes), ""
    if len(raw_bytes) > MAX_RESUME_BYTES:
        return False, "PDF exceeds the 20 MB safe attachment size limit.", safe_name, len(raw_bytes), ""
    digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
    return True, "", safe_name, len(raw_bytes), digest


def safe_resolve_resume_path(resumes_dir: Path, relative_path: str) -> Optional[Path]:
    """Resolve a stored relative path strictly inside resumes_dir (prevents path traversal)."""
    raw = (relative_path or "").strip()
    if not raw:
        return None
    root = Path(resumes_dir).resolve()
    candidate = Path(raw)
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None
    return resolved


def save_contact_custom_resume(
    config: AppConfig,
    db: EmailDatabase,
    contact_id: int,
    raw_bytes: bytes,
    original_filename: str,
) -> Tuple[str, str]:
    """Store a dedicated PDF for one HR contact safely and link it in SQLite.

    Returns (relative_stored_path, display_filename).
    """
    from datetime import datetime

    ok, err, safe_name, size_bytes, digest = validate_uploaded_pdf_bytes(
        raw_bytes, original_filename
    )
    if not ok:
        raise ValueError(err)

    contacts_dir = config.resumes_dir / "contacts"
    contacts_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{contact_id}_{safe_name}"
    dest = (contacts_dir / stored_filename).resolve()
    dest.relative_to(config.resumes_dir.resolve())  # traversal guard

    # Preserve original PDF bytes untouched
    dest.write_bytes(raw_bytes)
    rel_path = f"contacts/{stored_filename}"

    # Remove previous dedicated file for this contact only if it was a different file inside contacts/
    existing = db.get_contact_by_id(contact_id)
    if existing and existing.get("resume_path") and existing["resume_path"].startswith("contacts/"):
        old_path = safe_resolve_resume_path(config.resumes_dir, existing["resume_path"])
        if old_path and old_path != dest and old_path.exists():
            old_path.unlink(missing_ok=True)

    uploaded_at = datetime.now().isoformat(timespec="seconds")
    db.set_contact_resume(
        contact_id,
        resume_path=rel_path,
        resume_filename=safe_name,
        resume_size=size_bytes,
        resume_uploaded_at=uploaded_at,
        sha256_prefix=digest,
    )
    return rel_path, safe_name


def remove_contact_custom_resume(
    config: AppConfig, db: EmailDatabase, contact_id: int, delete_dedicated_file: bool = True
) -> None:
    """Clear a contact's assigned resume (falls back to default resume)."""
    contact = db.get_contact_by_id(contact_id)
    if not contact:
        return
    rel = (contact.get("resume_path") or "").strip()
    if delete_dedicated_file and rel.startswith("contacts/"):
        path = safe_resolve_resume_path(config.resumes_dir, rel)
        if path and path.exists():
            path.unlink(missing_ok=True)
    db.set_contact_resume(contact_id, resume_path="", resume_filename="")


def save_library_resume(
    config: AppConfig,
    db: EmailDatabase,
    raw_bytes: bytes,
    original_filename: str,
    display_name: str,
    category: str = "General",
    set_as_default: bool = False,
) -> int:
    """Save a reusable resume PDF into resumes/library/ and register in SQLite."""
    ok, err, safe_name, size_bytes, digest = validate_uploaded_pdf_bytes(
        raw_bytes, original_filename
    )
    if not ok:
        raise ValueError(err)

    library_dir = config.resumes_dir / "library"
    library_dir.mkdir(parents=True, exist_ok=True)
    dest = (library_dir / safe_name).resolve()
    dest.relative_to(config.resumes_dir.resolve())
    dest.write_bytes(raw_bytes)

    rel_path = f"library/{safe_name}"
    label = (display_name or "").strip() or safe_name
    cat = (category or "").strip() or "General"
    return db.upsert_library_resume(
        display_name=label,
        category=cat,
        filename=safe_name,
        stored_path=rel_path,
        file_size=size_bytes,
        sha256_prefix=digest,
        is_default=set_as_default,
    )


def delete_library_resume(
    config: AppConfig, db: EmailDatabase, resume_id: int
) -> None:
    """Delete a resume from Resume Library and clear dangling contact assignments."""
    entry = db.get_library_resume_by_id(resume_id)
    if not entry:
        return
    rel = entry["stored_path"]
    path = safe_resolve_resume_path(config.resumes_dir, rel)
    if path and path.exists():
        path.unlink(missing_ok=True)
    db.delete_library_resume(resume_id, clear_contacts_matching_path=rel)


def sync_root_pdfs_to_library(config: AppConfig, db: EmailDatabase) -> None:
    """Register any standalone PDFs sitting directly in resumes/ into the library view."""
    resumes_dir = Path(config.resumes_dir)
    if not resumes_dir.exists():
        return
    existing_paths = {r["stored_path"] for r in db.get_library_resumes()}
    for pdf in sorted(resumes_dir.glob("*.pdf"), key=lambda p: p.name.lower()):
        if pdf.name in existing_paths:
            continue
        ok, _, size_bytes, digest = validate_resume_pdf(pdf)
        if not ok:
            continue
        is_def = pdf.name == config.default_resume_filename and not db.get_default_library_resume()
        db.upsert_library_resume(
            display_name=pdf.stem.replace("_", " "),
            category="General",
            filename=pdf.name,
            stored_path=pdf.name,
            file_size=size_bytes,
            sha256_prefix=digest,
            is_default=is_def,
        )


def get_default_resume_info(config: AppConfig, db: EmailDatabase) -> Optional[Dict[str, Any]]:
    """Return the active default resume info dict or None if no default PDF exists."""
    sync_root_pdfs_to_library(config, db)
    default_row = db.get_default_library_resume()
    if default_row:
        path = safe_resolve_resume_path(config.resumes_dir, default_row["stored_path"])
        if path and path.exists():
            ok, _, size_bytes, digest = validate_resume_pdf(path)
            if ok:
                return {
                    "path": path,
                    "stored_path": default_row["stored_path"],
                    "filename": path.name,
                    "display_name": default_row["display_name"],
                    "size_bytes": size_bytes,
                    "digest": digest,
                }

    # Fallback to config.default_resume_filename or first valid PDF in resumes/
    root_dir = Path(config.resumes_dir)
    preferred = safe_resolve_resume_path(root_dir, config.default_resume_filename)
    if preferred and preferred.exists():
        ok, _, size_bytes, digest = validate_resume_pdf(preferred)
        if ok:
            return {
                "path": preferred,
                "stored_path": config.default_resume_filename,
                "filename": preferred.name,
                "display_name": preferred.stem,
                "size_bytes": size_bytes,
                "digest": digest,
            }

    for row in db.get_library_resumes():
        path = safe_resolve_resume_path(root_dir, row["stored_path"])
        if path and path.exists():
            ok, _, size_bytes, digest = validate_resume_pdf(path)
            if ok:
                return {
                    "path": path,
                    "stored_path": row["stored_path"],
                    "filename": path.name,
                    "display_name": row["display_name"],
                    "size_bytes": size_bytes,
                    "digest": digest,
                }
    return None


def resolve_contact_resume(
    config: AppConfig, db: EmailDatabase, contact: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Resolve the exact resume PDF to attach for an HR contact.

    Priority:
      1. Contact's assigned/uploaded custom resume (`contact['resume_path']`) -> 'Custom Resume'
      2. Default resume from Resume Library / Resume & Profile -> 'Default Resume'
      3. None -> 'No Resume'
    """
    if contact:
        rel = (contact.get("resume_path") or "").strip()
        if rel:
            path = safe_resolve_resume_path(config.resumes_dir, rel)
            if path and path.exists():
                ok, err, size_bytes, digest = validate_resume_pdf(path)
                if ok:
                    display_filename = (contact.get("resume_filename") or "").strip() or path.name
                    return {
                        "path": path,
                        "stored_path": rel,
                        "filename": display_filename,
                        "actual_filename": path.name,
                        "badge": "Custom Resume",
                        "size_bytes": size_bytes,
                        "digest": digest,
                        "valid": True,
                        "error": "",
                    }
                return {
                    "path": None,
                    "stored_path": rel,
                    "filename": contact.get("resume_filename") or path.name,
                    "actual_filename": path.name,
                    "badge": "No Resume",
                    "size_bytes": 0,
                    "digest": "",
                    "valid": False,
                    "error": err,
                }

    default_info = get_default_resume_info(config, db)
    if default_info:
        return {
            "path": default_info["path"],
            "stored_path": default_info["stored_path"],
            "filename": default_info["filename"],
            "actual_filename": default_info["filename"],
            "badge": "Default Resume",
            "size_bytes": default_info["size_bytes"],
            "digest": default_info["digest"],
            "valid": True,
            "error": "",
        }

    return {
        "path": None,
        "stored_path": "",
        "filename": "",
        "actual_filename": "",
        "badge": "No Resume",
        "size_bytes": 0,
        "digest": "",
        "valid": False,
        "error": "No resume PDF uploaded yet.",
    }


def resolve_strict_contact_pdf(
    config: AppConfig, contact: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Strictly resolve ONLY the PDF explicitly assigned to this contact (no silent fallback).

    Used by Smart Bulk Email Sending to guarantee no wrong company resume is ever attached.
    """
    if not contact:
        return {"valid": False, "path": None, "stored_path": "", "filename": "", "size_bytes": 0, "digest": "", "error": "Contact not found."}
    rel = (contact.get("resume_path") or "").strip()
    if not rel:
        return {
            "valid": False,
            "path": None,
            "stored_path": "",
            "filename": "",
            "size_bytes": 0,
            "digest": "",
            "error": "No PDF assigned to this HR contact.",
        }
    path = safe_resolve_resume_path(config.resumes_dir, rel)
    if not path or not path.exists():
        return {
            "valid": False,
            "path": None,
            "stored_path": rel,
            "filename": contact.get("resume_filename") or "",
            "size_bytes": 0,
            "digest": "",
            "error": "Assigned PDF file is missing on disk.",
        }
    ok, err, size_bytes, digest = validate_resume_pdf(path)
    if not ok:
        return {
            "valid": False,
            "path": None,
            "stored_path": rel,
            "filename": contact.get("resume_filename") or path.name,
            "size_bytes": 0,
            "digest": "",
            "error": err,
        }
    display_name = (contact.get("resume_filename") or "").strip() or path.name
    return {
        "valid": True,
        "path": path,
        "stored_path": rel,
        "filename": display_name,
        "size_bytes": size_bytes,
        "digest": digest,
        "uploaded_at": contact.get("resume_uploaded_at") or "",
        "error": "",
    }


def classify_contacts_for_sending(
    config: AppConfig, db: EmailDatabase, contacts: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Classify every contact cleanly into eligible vs excluded buckets (backend truth)."""
    from database import validate_email_address

    eligible: List[Dict[str, Any]] = []
    already_sent: List[Dict[str, Any]] = []
    missing_pdf: List[Dict[str, Any]] = []
    invalid_email: List[Dict[str, Any]] = []
    blocked: List[Dict[str, Any]] = []
    in_progress: List[Dict[str, Any]] = []

    for c in contacts:
        pdf_info = resolve_strict_contact_pdf(config, c)
        entry = {**c, "_pdf": pdf_info}

        if db.has_been_sent(c["email"], contact_id=c["id"]):
            entry["_reason"] = "Already Sent – Duplicate Sending Blocked"
            already_sent.append(entry)
            continue

        is_valid_em, _, em_err = validate_email_address(c["email"])
        if not is_valid_em:
            entry["_reason"] = f"Invalid email: {em_err}"
            invalid_email.append(entry)
            continue

        if c.get("is_blocked"):
            entry["_reason"] = "Blocked / Opted Out"
            blocked.append(entry)
            continue

        if c.get("in_progress"):
            entry["_reason"] = "Currently Being Processed"
            in_progress.append(entry)
            continue

        if not pdf_info["valid"]:
            entry["_reason"] = pdf_info["error"] or "Missing PDF"
            missing_pdf.append(entry)
            continue

        entry["_reason"] = "Ready to Send"
        eligible.append(entry)

    return {
        "total": len(contacts),
        "eligible": eligible,
        "already_sent": already_sent,
        "missing_pdf": missing_pdf,
        "invalid_email": invalid_email,
        "blocked": blocked,
        "in_progress": in_progress,
        "not_yet_sent": len(contacts) - len(already_sent),
    }


def locate_historical_attachment(
    resumes_dir: Path, stored_path: str = "", filename: str = ""
) -> Optional[Path]:
    """Safely find an attachment PDF referenced by a historical sent-email log."""
    root = Path(resumes_dir).resolve()
    if stored_path:
        cand = safe_resolve_resume_path(root, stored_path)
        if cand and cand.exists():
            return cand
    if filename:
        safe_name = sanitize_pdf_filename(filename)
        for sub in (safe_name, f"library/{safe_name}"):
            cand = safe_resolve_resume_path(root, sub)
            if cand and cand.exists():
                return cand
        contacts_dir = root / "contacts"
        if contacts_dir.exists():
            matches = sorted(contacts_dir.glob(f"*_{safe_name}"))
            if matches:
                return matches[0]
    return None


def list_all_available_resumes(config: AppConfig, db: EmailDatabase) -> List[Dict[str, Any]]:
    """Return all valid library/root resumes with resolved Path objects."""
    sync_root_pdfs_to_library(config, db)
    items: List[Dict[str, Any]] = []
    for row in db.get_library_resumes():
        path = safe_resolve_resume_path(config.resumes_dir, row["stored_path"])
        if path and path.exists():
            items.append({**row, "path": path})
    return items
