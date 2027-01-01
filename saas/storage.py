"""Private encrypted per-user resume PDF storage (never exposed as public permanent URLs)."""

from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import Tuple

from saas.crypto import SecretBox
from saas.models import ResumeFile

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class ResumeValidationError(ValueError):
    """Raised when an uploaded resume is invalid or exceeds size limits."""


def sanitize_pdf_filename(raw_name: str) -> str:
    base = Path(raw_name or "resume.pdf").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._") or "resume"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:160]


def validate_pdf_bytes(data: bytes, max_mb: int = 20) -> Tuple[int, str]:
    """Validate real PDF magic bytes, non-empty payload, and size limit. Returns (size, sha256)."""
    if not data:
        raise ResumeValidationError("Uploaded file is empty.")
    max_bytes = max_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise ResumeValidationError(f"PDF exceeds maximum size limit of {max_mb} MB.")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise ResumeValidationError("Only genuine PDF files (valid %PDF- header) are allowed.")
    return len(data), hashlib.sha256(data).hexdigest()


def build_storage_key(user_id: str, filename: str) -> str:
    safe_name = sanitize_pdf_filename(filename)
    return f"users/{user_id}/resumes/{uuid.uuid4().hex}_{safe_name}"


def store_encrypted_resume(box: SecretBox, user_id: str, filename: str, raw_bytes: bytes, max_mb: int = 20) -> dict:
    """Validate & Fernet-encrypt PDF bytes for private PostgreSQL storage (no public URL)."""
    file_size, sha256_hash = validate_pdf_bytes(raw_bytes, max_mb=max_mb)
    safe_name = sanitize_pdf_filename(filename)
    storage_key = build_storage_key(user_id, safe_name)
    encrypted_content = box.encrypt_bytes(raw_bytes)
    return {
        "filename": safe_name,
        "storage_provider": "postgres_enc",
        "storage_key": storage_key,
        "encrypted_content": encrypted_content,
        "file_size": file_size,
        "sha256_hash": sha256_hash,
    }


def read_resume_bytes(box: SecretBox, resume: ResumeFile) -> bytes:
    """Decrypt and return raw PDF bytes strictly for an authorized owner check."""
    if not resume or not resume.encrypted_content:
        raise ResumeValidationError("Resume file content is unavailable.")
    return box.decrypt_bytes(resume.encrypted_content)
