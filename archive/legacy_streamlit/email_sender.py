"""Personalized email builder, safe rich-text renderer, and individual Gmail API sender."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import time
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Callable, Optional, Tuple

from googleapiclient.errors import HttpError

from config import AppConfig
from database import validate_email_address, validate_profile_url

# Gmail API error reasons that mean daily/hard quota is exhausted — stop immediately.
HARD_QUOTA_REASONS = {
    "dailyLimitExceeded",
    "quotaExceeded",
    "limitExceeded",
}

# Transient rate/server errors eligible for bounded exponential backoff retries.
TRANSIENT_REASONS = {
    "rateLimitExceeded",
    "userRateLimitExceeded",
    "backendError",
    "internalError",
}


@dataclass
class SendOutcome:
    success: bool
    message_id: str = ""
    error_message: str = ""
    attempts: int = 1
    quota_exhausted: bool = False


def build_signature(
    sender_name: str,
    sender_institution: str,
    sender_degree: str = "",
    sender_branch: str = "",
    sender_graduation_year: str = "",
    sender_phone: str = "",
    sender_email: str = "",
) -> str:
    """Build a concise signature using only actually configured fields."""
    lines = [sender_name.strip() or "Jeetu Yadav"]
    academic = " · ".join(
        part.strip()
        for part in (sender_degree, sender_branch, sender_graduation_year)
        if part and part.strip()
    )
    if academic:
        lines.append(academic)
    if sender_institution.strip():
        lines.append(sender_institution.strip())
    contact_bits = [
        bit.strip() for bit in (sender_email, sender_phone) if bit and bit.strip()
    ]
    if contact_bits:
        lines.append(" | ".join(contact_bits))
    return "\n".join(lines)


def build_personalized_body(
    company_name: str,
    sender_name: str,
    sender_institution: str,
    linkedin_url: str,
    github_url: str,
    leetcode_url: str,
    sender_degree: str = "",
    sender_branch: str = "",
    sender_graduation_year: str = "",
    sender_cgpa: str = "",
    sender_skills: str = "",
    sender_phone: str = "",
    sender_email: str = "",
    template_body: str = "",
) -> str:
    """Create a truthful, professional Software Engineering Internship email body.

    Makes zero unverified claims about prior work experience, grades, or qualifications.
    Uses optional custom template placeholders when provided.
    """
    clean_company = (company_name or "your team").strip()
    li = (linkedin_url or "[Add LinkedIn URL in Resume & Profile]").strip()
    gh = (github_url or "[Add GitHub URL in Resume & Profile]").strip()
    lc = (leetcode_url or "[Add LeetCode URL in Resume & Profile]").strip()

    signature = build_signature(
        sender_name=sender_name,
        sender_institution=sender_institution,
        sender_degree=sender_degree,
        sender_branch=sender_branch,
        sender_graduation_year=sender_graduation_year,
        sender_phone=sender_phone,
        sender_email=sender_email,
    )

    if template_body and template_body.strip():
        replacements = {
            "{company_name}": clean_company,
            "{sender_name}": sender_name.strip(),
            "{sender_institution}": sender_institution.strip(),
            "{linkedin_url}": li,
            "{github_url}": gh,
            "{leetcode_url}": lc,
            "{degree}": sender_degree.strip(),
            "{branch}": sender_branch.strip(),
            "{graduation_year}": sender_graduation_year.strip(),
            "{cgpa}": sender_cgpa.strip(),
            "{skills}": sender_skills.strip(),
            "{phone}": sender_phone.strip(),
            "{email}": sender_email.strip(),
            "{signature}": signature,
        }
        rendered = template_body
        for key, value in replacements.items():
            rendered = rendered.replace(key, value)
        return rendered.strip()

    intro_bits = []
    if sender_degree.strip() and sender_branch.strip():
        intro_bits.append(f"a {sender_degree.strip()} student in {sender_branch.strip()}")
    elif sender_degree.strip():
        intro_bits.append(f"a {sender_degree.strip()} student")
    elif sender_branch.strip():
        intro_bits.append(f"a {sender_branch.strip()} student")
    else:
        intro_bits.append("a student")

    grad_suffix = (
        f" (Class of {sender_graduation_year.strip()})"
        if sender_graduation_year.strip()
        else ""
    )
    cgpa_line = f" with a CGPA of {sender_cgpa.strip()}" if sender_cgpa.strip() else ""
    skills_para = (
        f"My core skills include {sender_skills.strip()}.\n\n"
        if sender_skills.strip()
        else ""
    )

    return (
        f"Dear Hiring Team at {clean_company},\n\n"
        f"I hope this email finds you well. My name is {sender_name}, and I am "
        f"{intro_bits[0]} at {sender_institution}{grad_suffix}{cgpa_line}. "
        f"I am writing to express my interest in a Software Engineering Internship "
        f"opportunity at {clean_company}.\n\n"
        f"{skills_para}"
        f"I have attached my latest resume for your review. You can also explore my profiles below:\n"
        f"- LinkedIn: {li}\n"
        f"- GitHub: {gh}\n"
        f"- LeetCode: {lc}\n\n"
        f"I would be grateful for the opportunity to be considered for an internship position "
        f"and would be happy to share any additional details or connect for a conversation.\n\n"
        f"Thank you for your time and consideration.\n\n"
        f"Best regards,\n"
        f"{signature}"
    )


def _format_inline_markdown_to_html(text: str) -> str:
    """Safely escape text and convert bold, italic, and https:// links to HTML."""
    escaped = html.escape(text)
    # Markdown links [label](https://...)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https://[^)\s]+)\)",
        r'<a href="\2" style="color:#4F46E5;text-decoration:none;">\1</a>',
        escaped,
    )
    # Bare https URLs not already inside href="..."
    escaped = re.sub(
        r'(?<!href=")(?<!">)(https://[^\s<)]+)',
        r'<a href="\1" style="color:#4F46E5;text-decoration:none;">\1</a>',
        escaped,
    )
    # Bold **text**
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    # Italic *text*
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def render_body_to_safe_html(body_text: str) -> str:
    """Convert structured plain/markdown email body into clean, safe HTML for preview & MIME."""
    lines = (body_text or "").replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    list_items: list[str] = []

    def _flush_list() -> None:
        if list_items:
            items_html = "".join(
                f'<li style="margin:4px 0;">{item}</li>' for item in list_items
            )
            blocks.append(f'<ul style="margin:8px 0 12px 20px;padding:0;">{items_html}</ul>')
            list_items.clear()

    paragraph_lines: list[str] = []

    def _flush_paragraph() -> None:
        if paragraph_lines:
            joined = "<br>".join(paragraph_lines)
            blocks.append(
                f'<p style="margin:0 0 12px 0;line-height:1.65;color:#1E293B;">{joined}</p>'
            )
            paragraph_lines.clear()

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            _flush_list()
            _flush_paragraph()
            continue
        if stripped.startswith("- ") or stripped.startswith("• "):
            _flush_paragraph()
            list_items.append(_format_inline_markdown_to_html(stripped[2:].strip()))
        else:
            _flush_list()
            paragraph_lines.append(_format_inline_markdown_to_html(raw_line))

    _flush_list()
    _flush_paragraph()

    inner = "\n".join(blocks)
    return (
        '<div style="font-family:Inter,-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;'
        'font-size:14px;color:#1E293B;line-height:1.65;">'
        f"{inner}"
        "</div>"
    )


def strip_basic_markdown(body_text: str) -> str:
    """Produce a clean plain-text version alongside HTML rich formatting."""
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", body_text or "")
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", r"\1 (\2)", text)
    return text.strip()


def validate_sender_profile(config: AppConfig) -> Tuple[bool, list[str]]:
    """Verify LinkedIn, GitHub, and LeetCode URLs are real HTTPS profile links."""
    issues = []
    ok_li, err_li = validate_profile_url(config.linkedin_url, ("linkedin.com",))
    if not ok_li:
        issues.append(f"LinkedIn URL: {err_li}")
    ok_gh, err_gh = validate_profile_url(config.github_url, ("github.com",))
    if not ok_gh:
        issues.append(f"GitHub URL: {err_gh}")
    ok_lc, err_lc = validate_profile_url(config.leetcode_url, ("leetcode.com",))
    if not ok_lc:
        issues.append(f"LeetCode URL: {err_lc}")
    return len(issues) == 0, issues


def validate_resume_pdf(resume_path: Path) -> Tuple[bool, str, int, str]:
    """Validate that resume PDF exists and is readable without modifying it.

    Returns (is_valid, error_message, file_size_bytes, sha256_prefix).
    """
    path = Path(resume_path)
    if not path.exists() or not path.is_file():
        return False, f"Resume file not found: {path.name}", 0, ""
    if path.suffix.lower() != ".pdf":
        return False, "Selected resume must be a PDF file.", 0, ""
    try:
        data = path.read_bytes()
    except OSError as exc:
        return False, f"Could not read resume PDF: {exc}", 0, ""

    if len(data) == 0:
        return False, "Resume PDF file is empty.", 0, ""
    if not data.startswith(b"%PDF-"):
        return False, "File does not appear to be a valid PDF document.", 0, ""
    if len(data) > 20 * 1024 * 1024:
        return False, "Resume PDF exceeds the 20 MB safe Gmail attachment limit.", 0, ""

    digest = hashlib.sha256(data).hexdigest()[:12]
    return True, "", len(data), digest


def build_mime_message(
    to_email: str,
    subject: str,
    body: str,
    resume_path: Path,
    from_email: str = "",
    body_html: str = "",
    attachment_filename: str = "",
) -> EmailMessage:
    """Build an individual RFC-compliant MIME message with the exact PDF attached.

    Strictly sets a single recipient in 'To' and never uses CC or BCC.
    """
    is_valid, normalized_to, err = validate_email_address(to_email)
    if not is_valid:
        raise ValueError(f"Invalid recipient email '{to_email}': {err}")

    clean_subject = (subject or "").replace("\r", " ").replace("\n", " ").strip()
    if not clean_subject:
        raise ValueError("Email subject cannot be empty.")

    clean_body = (body or "").strip()
    if not clean_body:
        raise ValueError("Email body cannot be empty.")

    ok_pdf, pdf_err, _, _ = validate_resume_pdf(resume_path)
    if not ok_pdf:
        raise ValueError(pdf_err)

    msg = EmailMessage()
    msg["To"] = normalized_to
    if from_email.strip():
        msg["From"] = from_email.strip()
    msg["Subject"] = clean_subject

    plain_body = strip_basic_markdown(clean_body)
    msg.set_content(plain_body, subtype="plain", charset="utf-8")

    if body_html.strip():
        msg.add_alternative(body_html.strip(), subtype="html", charset="utf-8")
    elif any(marker in clean_body for marker in ("**", "*", "](https://")):
        msg.add_alternative(
            render_body_to_safe_html(clean_body), subtype="html", charset="utf-8"
        )

    # Read exact original bytes without modifying the resume PDF.
    pdf_bytes = Path(resume_path).read_bytes()
    display_filename = (attachment_filename or "").strip() or Path(resume_path).name
    if not display_filename.lower().endswith(".pdf"):
        display_filename += ".pdf"
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=Path(display_filename).name,
    )
    return msg


def _parse_gmail_http_error(exc: HttpError) -> Tuple[str, bool, bool]:
    """Parse Gmail HttpError -> (readable_message, is_retryable, is_hard_quota)."""
    status_code = getattr(exc.resp, "status", 0)
    reason = ""
    detail = str(exc)

    raw_content = getattr(exc, "content", b"")
    if raw_content:
        try:
            payload = json.loads(raw_content.decode("utf-8", errors="replace"))
            err_obj = payload.get("error", {})
            detail = err_obj.get("message", detail)
            errors = err_obj.get("errors", [])
            if errors and isinstance(errors, list):
                reason = str(errors[0].get("reason", ""))
        except (ValueError, TypeError, AttributeError):
            pass

    if reason in HARD_QUOTA_REASONS:
        return (
            f"Gmail quota exhausted (HTTP {status_code}, {reason}): {detail}",
            False,
            True,
        )

    if status_code == 429 or reason in TRANSIENT_REASONS or 500 <= int(status_code or 0) < 600:
        return (
            f"Temporary Gmail API error (HTTP {status_code}, {reason or 'transient'}): {detail}",
            True,
            False,
        )

    return (
        f"Gmail API error (HTTP {status_code}{', ' + reason if reason else ''}): {detail}",
        False,
        False,
    )


def send_single_email(
    gmail_service,
    to_email: str,
    subject: str,
    body: str,
    resume_path: Path,
    from_email: str = "",
    body_html: str = "",
    max_retries: int = 2,
    sleep_fn: Callable[[float], None] = time.sleep,
    attachment_filename: str = "",
) -> SendOutcome:
    """Send ONE individual email via Gmail API with bounded retry handling.

    Never retries indefinitely; hard quota errors stop immediately without retry.
    """
    bounded_retries = max(0, min(3, int(max_retries)))

    try:
        mime_msg = build_mime_message(
            to_email=to_email,
            subject=subject,
            body=body,
            resume_path=resume_path,
            from_email=from_email,
            body_html=body_html,
            attachment_filename=attachment_filename,
        )
    except ValueError as exc:
        return SendOutcome(success=False, error_message=str(exc), attempts=1)

    raw_encoded = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode("ascii")
    payload = {"raw": raw_encoded}

    total_attempts = bounded_retries + 1
    last_error = ""

    for attempt in range(1, total_attempts + 1):
        try:
            response = (
                gmail_service.users()
                .messages()
                .send(userId="me", body=payload)
                .execute()
            )
            message_id = str(response.get("id", ""))
            return SendOutcome(
                success=True,
                message_id=message_id,
                attempts=attempt,
            )
        except HttpError as exc:
            err_msg, is_retryable, is_hard_quota = _parse_gmail_http_error(exc)
            last_error = err_msg
            if is_hard_quota:
                return SendOutcome(
                    success=False,
                    error_message=err_msg,
                    attempts=attempt,
                    quota_exhausted=True,
                )
            if not is_retryable or attempt >= total_attempts:
                return SendOutcome(
                    success=False,
                    error_message=err_msg,
                    attempts=attempt,
                )
            backoff_seconds = min(30.0, 2.0**attempt)
            sleep_fn(backoff_seconds)
        except Exception as exc:
            last_error = f"Unexpected send error: {exc}"
            return SendOutcome(
                success=False,
                error_message=last_error,
                attempts=attempt,
            )

    return SendOutcome(
        success=False,
        error_message=last_error or "Unknown failure.",
        attempts=total_attempts,
    )
