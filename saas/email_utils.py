"""Multi-tenant email utilities: validation, smart/AI drafting, safe MIME (no CC/BCC), Gmail sending."""

from __future__ import annotations

import base64
import html
import io
import re
import time
from dataclasses import dataclass
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Optional, Tuple

import httpx
from email_validator import EmailNotValidError, validate_email
from googleapiclient.errors import HttpError

from saas.config import Settings
from saas.models import UserProfile

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def validate_email_addr(raw: str) -> Tuple[bool, str, str]:
    value = (raw or "").strip()
    if not value:
        return False, "", "Email address is required."
    try:
        res = validate_email(value, check_deliverability=False)
        return True, res.normalized.lower(), ""
    except EmailNotValidError as exc:
        return False, "", str(exc)


def validate_https_url(raw: str, expected_domain: str = "") -> bool:
    value = (raw or "").strip()
    if not value:
        return False
    if not value.lower().startswith("https://"):
        return False
    if expected_domain and expected_domain.lower() not in value.lower():
        return False
    return True


def build_personalized_email_body(
    company_name: str,
    profile: Optional[UserProfile],
    hr_name: str = "",
    job_role: str = "",
    template_body: str = "",
) -> str:
    """Build a truthful, personalized outreach body strictly from THIS user's own profile."""
    name = (profile.full_name if profile else "") or "Candidate"
    inst = (profile.institution if profile else "") or ""
    degree = (profile.degree if profile else "") or ""
    branch = (profile.branch if profile else "") or ""
    grad_year = (profile.graduation_year if profile else "") or ""
    cgpa = (profile.cgpa if profile else "") or ""
    skills = (profile.skills if profile else "") or ""
    phone = (profile.phone if profile else "") or ""
    linkedin = (profile.linkedin_url if profile else "") or ""
    github = (profile.github_url if profile else "") or ""
    leetcode = (profile.leetcode_url if profile else "") or ""
    signature = (profile.signature if profile else "") or ""

    greeting = f"Dear {hr_name.strip()}," if hr_name.strip() else f"Dear {company_name.strip()} Hiring Team,"
    role_phrase = job_role.strip() or "Software Engineering Internship"

    if template_body.strip():
        return (
            template_body.replace("{company_name}", company_name.strip())
            .replace("{hr_name}", hr_name.strip() or f"{company_name.strip()} Hiring Team")
            .replace("{job_role}", role_phrase)
            .replace("{sender_name}", name)
            .replace("{institution}", inst)
            .replace("{skills}", skills)
            .replace("{linkedin_url}", linkedin)
            .replace("{github_url}", github)
            .replace("{leetcode_url}", leetcode)
        )

    edu_parts = [p for p in [degree, branch] if p]
    edu_line = " in ".join(edu_parts) if len(edu_parts) == 2 else (edu_parts[0] if edu_parts else "")
    if inst:
        edu_line = f"{edu_line} at {inst}".strip() if edu_line else f"student at {inst}"
    if grad_year:
        edu_line = f"{edu_line} (Class of {grad_year})"
    if cgpa:
        edu_line = f"{edu_line}, CGPA: {cgpa}"

    lines = [
        greeting,
        "",
        f"I hope you are doing well. I am writing to express my strong interest in the {role_phrase} opportunity at {company_name.strip()}.",
    ]
    if edu_line:
        lines.append(f"\nI am currently pursuing {edu_line}.")
    if skills:
        lines.append(f"My core technical skills include: {skills}.")
    lines.append("\nI have attached my resume for your review and would welcome the opportunity to discuss how I can contribute to your engineering team.")

    profile_links = []
    if linkedin:
        profile_links.append(f"LinkedIn: {linkedin}")
    if github:
        profile_links.append(f"GitHub: {github}")
    if leetcode:
        profile_links.append(f"LeetCode: {leetcode}")
    if profile_links:
        lines.append("\nProfiles:\n" + "\n".join(profile_links))

    lines.append("")
    if signature.strip():
        lines.append(signature.strip())
    else:
        lines.append("Best regards,")
        lines.append(name)
        if inst:
            lines.append(inst)
        if phone:
            lines.append(f"Phone: {phone}")
    return "\n".join(lines).strip()


def generate_ai_email_draft(
    settings: Settings,
    company_name: str,
    hr_name: str,
    job_role: str,
    profile: Optional[UserProfile],
    tone: str = "professional",
) -> Tuple[str, str, str]:
    """Generate a personalized email (uses Gemini API if GEMINI_API_KEY is configured, else smart deterministic draft)."""
    role = (job_role or "Software Engineering Internship").strip()
    name = (profile.full_name if profile else "") or "Candidate"
    inst = (profile.institution if profile else "") or ""
    default_subject = f"Application for {role} – {name}" + (f" | {inst}" if inst else "")

    if not settings.gemini_api_key:
        body = build_personalized_email_body(company_name, profile, hr_name=hr_name, job_role=role)
        return default_subject, body, "smart_template"

    skills = (profile.skills if profile else "") or ""
    degree = f"{profile.degree} {profile.branch}".strip() if profile else ""
    prompt = (
        f"Write a concise, genuine, truthful {tone} internship/job outreach email (under 170 words) to "
        f"{hr_name or company_name + ' Hiring Team'} at {company_name} for the role '{role}'. "
        f"Sender details (use ONLY these facts — NEVER invent experience, projects, or metrics):\n"
        f"- Name: {name}\n- Institution: {inst}\n- Program: {degree}\n- Skills: {skills}\n"
        f"- LinkedIn: {profile.linkedin_url if profile else ''}\n"
        f"- GitHub: {profile.github_url if profile else ''}\n"
        f"- LeetCode: {profile.leetcode_url if profile else ''}\n"
        f"Return plain email body only (no markdown fences, no subject line)."
    )
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
        if resp.status_code == 200:
            data = resp.json()
            text_out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if text_out:
                return default_subject, text_out, "gemini_ai"
    except Exception:
        pass

    body = build_personalized_email_body(company_name, profile, hr_name=hr_name, job_role=role)
    return default_subject, body, "smart_template_fallback"


def body_to_safe_html(body: str) -> str:
    escaped = html.escape(body or "")
    # Auto-link https:// URLs safely
    escaped = re.sub(
        r"(https://[^\s<>&]+)",
        r'<a href="\1" style="color:#5638F5;text-decoration:none;">\1</a>',
        escaped,
    )
    return f'<div style="font-family:Inter,Arial,sans-serif;font-size:14px;line-height:1.65;color:#111827;">{escaped.replace(chr(10), "<br>")}</div>'


@dataclass
class SendOutcome:
    success: bool
    message_id: str = ""
    error_message: str = ""
    attempts: int = 1
    quota_exceeded: bool = False


def build_mime_message(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str,
    pdf_bytes: Optional[bytes],
    attachment_filename: str,
    from_email: str = "",
) -> Dict[str, str]:
    """Build single-recipient Gmail MIME message (NEVER includes CC/BCC)."""
    outer = MIMEMultipart("mixed")
    outer["To"] = to_email
    if from_email:
        outer["From"] = from_email
    outer["Subject"] = subject

    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(body_text, "plain", "utf-8"))
    alt.attach(MIMEText(body_html or body_to_safe_html(body_text), "html", "utf-8"))
    outer.attach(alt)

    if pdf_bytes:
        part = MIMEBase("application", "pdf")
        part.set_payload(pdf_bytes)
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f'attachment; filename="{attachment_filename or "resume.pdf"}"',
        )
        outer.attach(part)

    raw = base64.urlsafe_b64encode(outer.as_bytes()).decode("ascii")
    return {"raw": raw}


def send_via_gmail_api(
    gmail_service,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str,
    pdf_bytes: Optional[bytes],
    attachment_filename: str,
    from_email: str = "",
    max_retries: int = 2,
) -> SendOutcome:
    payload = build_mime_message(
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        pdf_bytes=pdf_bytes,
        attachment_filename=attachment_filename,
        from_email=from_email,
    )
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            res = gmail_service.users().messages().send(userId="me", body=payload).execute()
            return SendOutcome(success=True, message_id=str(res.get("id", "")), attempts=attempts)
        except HttpError as exc:
            status_code = getattr(exc.resp, "status", 0)
            msg = str(exc)
            if status_code in (403,) and any(k in msg.lower() for k in ("quota", "limit exceeded", "rate limit")):
                return SendOutcome(success=False, error_message="Gmail sending quota reached. Batch paused safely.", attempts=attempts, quota_exceeded=True)
            if status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(min(2 ** attempt, 4))
                continue
            return SendOutcome(success=False, error_message=f"Gmail API error (HTTP {status_code}): {msg[:300]}", attempts=attempts)
        except Exception as exc:
            return SendOutcome(success=False, error_message=str(exc)[:300], attempts=attempts)
    return SendOutcome(success=False, error_message="Send failed after retries.", attempts=attempts)


def extract_contacts_from_upload(filename: str, raw_bytes: bytes) -> List[Dict[str, str]]:
    """Parse HR contacts from CSV, Excel (.xlsx/.xls), or PDF list files."""
    import pandas as pd

    lower = (filename or "").lower()
    rows: List[Dict[str, str]] = []

    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        full_text = "\n".join((p.extract_text() or "") for p in reader.pages)
        seen = set()
        for line in full_text.splitlines():
            for match in EMAIL_REGEX.findall(line):
                ok, norm, _ = validate_email_addr(match)
                if not ok or norm in seen:
                    continue
                seen.add(norm)
                company_guess = line.replace(match, "").strip(" ,;|-–:\t")[:80]
                if not company_guess or "@" in company_guess:
                    dom = norm.split("@")[1].split(".")[0]
                    company_guess = dom.replace("-", " ").title()
                rows.append({"company_name": company_guess, "hr_name": "", "hr_email": norm, "job_role": ""})
        return rows

    if lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw_bytes))
    else:
        df = pd.read_csv(io.BytesIO(raw_bytes))

    col_map = {str(c).strip().lower(): c for c in df.columns}
    email_col = next((col_map[k] for k in col_map if "email" in k or "mail" in k), None)
    company_col = next((col_map[k] for k in col_map if "company" in k or "org" in k), None)
    name_col = next((col_map[k] for k in col_map if "hr name" in k or "recruiter" in k or k == "name"), None)
    role_col = next((col_map[k] for k in col_map if "role" in k or "position" in k or "job" in k), None)

    if not email_col:
        raise ValueError("Could not find an Email column (expected 'HR Email ID' or 'Email').")

    for _, r in df.iterrows():
        raw_em = str(r.get(email_col, "") or "").strip()
        if not raw_em or raw_em.lower() == "nan":
            continue
        ok, norm, _ = validate_email_addr(raw_em)
        if not ok:
            continue
        comp = str(r.get(company_col, "") or "").strip() if company_col else ""
        if not comp or comp.lower() == "nan":
            comp = norm.split("@")[1].split(".")[0].replace("-", " ").title()
        hr_n = str(r.get(name_col, "") or "").strip() if name_col else ""
        if hr_n.lower() == "nan":
            hr_n = ""
        role = str(r.get(role_col, "") or "").strip() if role_col else ""
        if role.lower() == "nan":
            role = ""
        rows.append({"company_name": comp[:180], "hr_name": hr_n[:140], "hr_email": norm, "job_role": role[:160]})
    return rows
