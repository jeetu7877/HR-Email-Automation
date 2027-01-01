"""Automated Follow-up Draft Generation Service (Gmail Drafts API + Gemini AI).

Safety & honesty guarantees:
- NEVER sends any email automatically (only creates/updates Gmail Drafts).
- Verifies replies using HRReply DB records AND live Gmail thread/header checks
  (threadId, Message-ID, In-Reply-To, References, sender email) — never subject-only.
- Prevents duplicate drafts via UNIQUE (user_id, sent_history_id, cycle_number) + savepoints.
- Automatically cancels pending follow-up drafts when a reply arrives later.
- Never logs or exposes OAuth tokens, refresh tokens, or API keys.
"""

from __future__ import annotations

import base64
import datetime
import json
import logging
import re
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple

import httpx
from googleapiclient.errors import HttpError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from saas.config import Settings
from saas.crypto import SecretBox
from saas.db import system_session, tenant_session
from saas.email_utils import body_to_safe_html
from saas.models import (
    EmailSendHistory,
    FollowUpDraft,
    GmailConnection,
    HRContact,
    HRReply,
    UserProfile,
    UserSetting,
)
from saas.oauth import OAuthError, build_user_gmail_service
from saas.reply_tracker import GMAIL_READONLY_SCOPE, _extract_email, _headers_map

logger = logging.getLogger(__name__)

GMAIL_COMPOSE_SCOPE = "https://www.googleapis.com/auth/gmail.compose"


def _ensure_utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _reply_subject(original_subject: str) -> str:
    subj = (original_subject or "Application Follow-Up").strip()
    if subj.lower().startswith("re:"):
        return subj[:340]
    return f"Re: {subj}"[:340]


def _build_followup_mime(
    to_email: str,
    from_email: str,
    subject: str,
    body_text: str,
    body_html: str,
    thread_id: str = "",
    in_reply_to: str = "",
    references: str = "",
) -> Dict[str, Any]:
    """Build single-recipient reply MIME payload for Gmail Drafts API (no CC/BCC)."""
    msg = MIMEMultipart("alternative")
    msg["To"] = to_email
    if from_email:
        msg["From"] = from_email
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = f"{references} {in_reply_to}".strip() if references else in_reply_to

    msg.attach(MIMEText(body_text, "plain", "utf-8"))
    msg.attach(MIMEText(body_html or body_to_safe_html(body_text), "html", "utf-8"))

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    payload: Dict[str, Any] = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id
    return {"message": payload}


def _has_stored_reply(
    sent: EmailSendHistory,
    replied_sent_ids: set[str],
    replied_thread_ids: set[str],
    replied_rfc_ids: set[str],
    replied_sender_emails: set[str],
) -> bool:
    """Check existing HRReply rows using threadId, In-Reply-To, References, sent_history_id, and sender."""
    if sent.id in replied_sent_ids:
        return True
    if sent.gmail_thread_id and sent.gmail_thread_id in replied_thread_ids:
        return True
    if sent.rfc_message_id and sent.rfc_message_id.strip().lower() in replied_rfc_ids:
        return True
    if sent.normalized_email and sent.normalized_email.strip().lower() in replied_sender_emails:
        return True
    return False


def _thread_has_external_reply(gmail_svc, thread_id: str, my_gmail: str, sent_msg_id: str) -> bool:
    """Verify live against Gmail thread metadata that no non-self reply arrived (beyond subject!)."""
    if not thread_id or gmail_svc is None:
        return False
    try:
        thread = (
            gmail_svc.users()
            .threads()
            .get(userId="me", id=thread_id, format="metadata", metadataHeaders=["From", "In-Reply-To", "References"])
            .execute()
        )
    except HttpError as exc:
        if getattr(exc.resp, "status", 0) in (403, 404):
            return False
        logger.debug("Thread check skipped for %s: %s", thread_id, exc)
        return False
    except Exception:
        return False

    my_norm = (my_gmail or "").strip().lower()
    for m in thread.get("messages") or []:
        mid = str(m.get("id", "") or "")
        labels = set(m.get("labelIds") or [])
        if mid == sent_msg_id or "SENT" in labels or "DRAFT" in labels:
            continue
        hdrs = _headers_map(m.get("payload") or {})
        sender = _extract_email(hdrs.get("from", ""))
        if sender and (not my_norm or sender != my_norm):
            return True
    return False


def generate_followup_content(
    settings: Settings,
    company_name: str,
    hr_name: str,
    job_role: str,
    original_subject: str,
    original_body: str,
    days_elapsed: int,
    profile: Optional[UserProfile],
    cycle_number: int = 1,
    variation_seed: int = 0,
) -> Tuple[str, str, str]:
    """Generate a polite, concise, non-repetitive follow-up email (never repeats original body)."""
    comp = (company_name or "your company").strip()
    role = (job_role or "the role").strip()
    name = (profile.full_name if profile else "") or "Candidate"
    inst = (profile.institution if profile else "") or ""
    greeting = f"Hi {hr_name.strip()}," if hr_name.strip() else f"Hi {comp} Hiring Team,"
    default_subj = _reply_subject(original_subject)

    if settings.gemini_api_key:
        prompt = (
            f"Write ONE concise, polite, professional, human-sounding follow-up email (55–90 words) "
            f"because there has been no reply {days_elapsed} days after the initial application.\n"
            f"Context:\n"
            f"- Company: {comp}\n"
            f"- HR Name: {hr_name or '(unknown — address Hiring Team)'}\n"
            f"- Role: {role}\n"
            f"- Follow-up Cycle: #{cycle_number}\n"
            f"- Original Subject: {original_subject}\n"
            f"- Original Email Summary (DO NOT repeat or copy sentences from this): {(original_body or '')[:900]}\n"
            f"- Candidate Name: {name}\n"
            f"- Institution: {inst}\n\n"
            "Rules:\n"
            "- Never repeat the original email verbatim or re-list all skills.\n"
            "- Be respectful of HR's time; ask briefly about next steps or timeline.\n"
            "- Do NOT invent experience, company facts, or openings.\n"
            "- Keep subject as a natural reply thread subject (e.g. 'Re: ...').\n"
            "Return STRICT JSON ONLY (no markdown fences): {\"subject\": \"...\", \"body\": \"...\"}"
        )
        try:
            url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
            if resp.status_code == 200:
                raw_txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw_txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_txt, flags=re.IGNORECASE | re.DOTALL).strip()
                parsed = json.loads(raw_txt)
                subj_out = str(parsed.get("subject", "")).strip()[:340] or default_subj
                body_out = str(parsed.get("body", "")).strip()
                if body_out:
                    return subj_out, body_out, "gemini_ai"
        except Exception as exc:
            logger.debug("Gemini follow-up generation fell back to template: %s", exc)

    # Concise, polite, non-repetitive deterministic fallback
    idx = (sum(ord(ch) for ch in comp.lower()) + variation_seed + cycle_number) % 3
    openers = [
        f"I hope you're having a good week. I wanted to kindly follow up on my note from {days_elapsed} days ago regarding {role} opportunities at {comp}.",
        f"I hope this finds you well. Checking in briefly on my earlier application for {role} at {comp} sent about {days_elapsed} days ago.",
        f"Just following up politely on my previous email regarding {role} at {comp}. I understand you have a busy schedule.",
    ]
    closers = [
        "Please let me know if there are any updates or if you need any additional information from my side.",
        "I remain very interested in contributing to your team and would appreciate any update on the timeline or next steps.",
        "Whenever you have a moment, I would be grateful to hear about next steps or whether there is a better point of contact.",
    ]
    sig_lines = ["Best regards,", name]
    if inst:
        sig_lines.append(inst)
    body = f"{greeting}\n\n{openers[idx]}\n\n{closers[idx]}\n\n" + "\n".join(sig_lines)
    return default_subj, body, "rule_based"


def cancel_pending_followups_for_reply(
    db,
    user_id: str,
    sent_history_id: Optional[str],
    contact_id: Optional[str] = None,
    thread_id: str = "",
) -> int:
    """Mark any pending/active follow-up drafts as cancelled_replied when an HR reply arrives."""
    stmt = select(FollowUpDraft).where(
        FollowUpDraft.user_id == user_id,
        FollowUpDraft.status.in_(["draft_created", "error"]),
    )
    rows = db.execute(stmt).scalars().all()
    cancelled = 0
    now = datetime.datetime.now(datetime.timezone.utc)
    for row in rows:
        if (
            (sent_history_id and row.sent_history_id == sent_history_id)
            or (thread_id and row.gmail_thread_id and row.gmail_thread_id == thread_id)
            or (contact_id and row.contact_id and row.contact_id == contact_id)
        ):
            row.status = "cancelled_replied"
            row.error_message = ""
            row.updated_at = now
            cancelled += 1
    return cancelled


def _create_or_update_gmail_draft(
    gmail_svc,
    existing_draft_id: str,
    to_email: str,
    from_email: str,
    subject: str,
    body_text: str,
    body_html: str,
    thread_id: str,
    in_reply_to: str,
) -> Tuple[str, str]:
    """Create (or update) a Gmail Draft in the original thread. NEVER sends."""
    payload = _build_followup_mime(
        to_email=to_email,
        from_email=from_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        thread_id=thread_id,
        in_reply_to=in_reply_to,
    )
    if existing_draft_id:
        try:
            updated = gmail_svc.users().drafts().update(userId="me", id=existing_draft_id, body=payload).execute()
            msg = updated.get("message") or {}
            return str(updated.get("id", existing_draft_id)), str(msg.get("id", ""))
        except HttpError as exc:
            # If user deleted draft manually in Gmail (404), recreate cleanly
            if getattr(exc.resp, "status", 0) != 404:
                raise
    created = gmail_svc.users().drafts().create(userId="me", body=payload).execute()
    msg = created.get("message") or {}
    return str(created.get("id", "")), str(msg.get("id", ""))


def generate_followups_for_user(
    settings: Settings,
    box: SecretBox,
    session_factory,
    user_id: str,
    delay_days_override: Optional[int] = None,
    cycle_number: int = 1,
    gmail_service_override=None,
) -> Dict[str, Any]:
    """Check eligible sent emails for ONE user and create Gmail follow-up drafts (never sends)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    checked = created = skipped_recent = skipped_replied = skipped_dup = errors = cancelled_late = 0

    try:
        with tenant_session(session_factory, user_id) as db:
            conn = db.execute(
                select(GmailConnection).where(GmailConnection.user_id == user_id, GmailConnection.is_active.is_(True))
            ).scalar_one_or_none()
            if not conn:
                return {"ok": False, "error": "Gmail not connected.", "checked": 0, "created": 0, "skipped_recent": 0, "skipped_replied": 0, "skipped_dup": 0, "errors": 0, "cancelled": 0}

            scopes_str = conn.scopes or ""
            if gmail_service_override is None and GMAIL_COMPOSE_SCOPE not in scopes_str:
                return {
                    "ok": False,
                    "error": "Missing Gmail draft permission (gmail.compose). Click Reconnect Gmail and check the 'Manage drafts and send email' permission box.",
                    "checked": 0, "created": 0, "skipped_recent": 0, "skipped_replied": 0, "skipped_dup": 0, "errors": 0, "cancelled": 0,
                }

            uset = db.execute(select(UserSetting).where(UserSetting.user_id == user_id)).scalar_one_or_none()
            delay_days = (
                max(1, min(90, int(delay_days_override)))
                if delay_days_override is not None
                else max(1, min(90, int(uset.followup_delay_days if uset else settings.followup_default_delay_days)))
            )
            cutoff = now - datetime.timedelta(days=delay_days)
            can_read_threads = gmail_service_override is not None or (GMAIL_READONLY_SCOPE in scopes_str)

            gmail_svc = gmail_service_override or build_user_gmail_service(settings, box, conn, db)
            my_gmail = (conn.gmail_email or "").strip().lower()
            profile = db.execute(select(UserProfile).where(UserProfile.user_id == user_id)).scalar_one_or_none()

            # Build reply lookup sets strictly from THIS user's HRReply records
            replies = db.execute(select(HRReply).where(HRReply.user_id == user_id)).scalars().all()
            replied_sent_ids = {r.sent_history_id for r in replies if r.sent_history_id}
            replied_thread_ids = {r.gmail_thread_id for r in replies if r.gmail_thread_id}
            replied_rfc_ids: set[str] = set()
            for r in replies:
                if r.in_reply_to:
                    replied_rfc_ids.add(r.in_reply_to.strip().lower())
                if r.references_header:
                    for tok in r.references_header.split():
                        if tok.strip():
                            replied_rfc_ids.add(tok.strip().lower())
            replied_sender_emails = {r.hr_email.strip().lower() for r in replies if r.hr_email}

            existing_followups = {
                (f.sent_history_id, f.cycle_number): f
                for f in db.execute(select(FollowUpDraft).where(FollowUpDraft.user_id == user_id)).scalars().all()
            }
            contacts_by_id = {
                c.id: c for c in db.execute(select(HRContact).where(HRContact.user_id == user_id)).scalars().all()
            }

            sent_rows = db.execute(
                select(EmailSendHistory)
                .where(
                    EmailSendHistory.user_id == user_id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
                .order_by(EmailSendHistory.sent_at.asc())
            ).scalars().all()

            for sent in sent_rows:
                checked += 1
                sent_at = _ensure_utc(sent.sent_at) or now
                has_reply = _has_stored_reply(
                    sent, replied_sent_ids, replied_thread_ids, replied_rfc_ids, replied_sender_emails
                )
                if not has_reply and can_read_threads and sent.gmail_thread_id:
                    has_reply = _thread_has_external_reply(gmail_svc, sent.gmail_thread_id, my_gmail, sent.gmail_message_id)

                if has_reply:
                    skipped_replied += 1
                    cancelled_late += cancel_pending_followups_for_reply(
                        db, user_id, sent.id, sent.contact_id, sent.gmail_thread_id
                    )
                    continue

                if sent_at > cutoff:
                    skipped_recent += 1
                    continue

                # Duplicate prevention: never create a second draft for the same email & cycle
                existing = existing_followups.get((sent.id, cycle_number))
                if existing and existing.status in ("draft_created", "not_needed", "cancelled_replied"):
                    skipped_dup += 1
                    continue

                contact = contacts_by_id.get(sent.contact_id) if sent.contact_id else None
                days_elapsed = max(delay_days, (now - sent_at).days)
                hr_name = contact.hr_name if contact else ""
                job_role = contact.job_role if contact else ""
                company_name = (contact.company_name if contact else sent.company_name) or "Company"

                subj, body, gen_src = generate_followup_content(
                    settings=settings,
                    company_name=company_name,
                    hr_name=hr_name,
                    job_role=job_role,
                    original_subject=sent.subject,
                    original_body=sent.body,
                    days_elapsed=days_elapsed,
                    profile=profile,
                    cycle_number=cycle_number,
                )
                body_html = body_to_safe_html(body)

                draft_id = ""
                draft_msg_id = ""
                err_msg = ""
                status_val = "draft_created"
                try:
                    draft_id, draft_msg_id = _create_or_update_gmail_draft(
                        gmail_svc=gmail_svc,
                        existing_draft_id=existing.gmail_draft_id if existing else "",
                        to_email=sent.recipient_email,
                        from_email=my_gmail,
                        subject=subj,
                        body_text=body,
                        body_html=body_html,
                        thread_id=sent.gmail_thread_id or "",
                        in_reply_to=sent.rfc_message_id or "",
                    )
                except HttpError as exc:
                    status_val = "error"
                    err_msg = f"Gmail Draft API error (HTTP {getattr(exc.resp, 'status', 0)}): {str(exc)[:280]}"
                    errors += 1
                    logger.warning("Follow-up draft error for %s: %s", sent.recipient_email, err_msg)
                except Exception as exc:
                    status_val = "error"
                    err_msg = str(exc)[:280]
                    errors += 1
                    logger.warning("Follow-up draft exception for %s: %s", sent.recipient_email, err_msg)

                try:
                    with db.begin_nested():
                        if existing:
                            existing.subject = subj
                            existing.body = body
                            existing.body_html = body_html
                            existing.gmail_draft_id = draft_id
                            existing.gmail_draft_message_id = draft_msg_id
                            existing.generation_source = gen_src
                            existing.status = status_val
                            existing.error_message = err_msg
                            existing.updated_at = now
                        else:
                            row = FollowUpDraft(
                                user_id=user_id,
                                sent_history_id=sent.id,
                                contact_id=sent.contact_id,
                                company_name=company_name[:200],
                                hr_name=hr_name[:160],
                                hr_email=sent.recipient_email,
                                job_role=job_role[:200],
                                cycle_number=cycle_number,
                                original_sent_at=sent_at,
                                original_subject=sent.subject[:350],
                                gmail_thread_id=sent.gmail_thread_id or "",
                                original_rfc_message_id=sent.rfc_message_id or "",
                                subject=subj,
                                body=body,
                                body_html=body_html,
                                gmail_draft_id=draft_id,
                                gmail_draft_message_id=draft_msg_id,
                                generation_source=gen_src,
                                status=status_val,
                                error_message=err_msg,
                            )
                            db.add(row)
                            db.flush()
                            existing_followups[(sent.id, cycle_number)] = row
                        if status_val == "draft_created":
                            created += 1
                except IntegrityError:
                    skipped_dup += 1
                    continue

        return {
            "ok": True,
            "checked": checked,
            "created": created,
            "skipped_recent": skipped_recent,
            "skipped_replied": skipped_replied,
            "skipped_dup": skipped_dup,
            "cancelled": cancelled_late,
            "errors": errors,
        }
    except OAuthError as exc:
        return {"ok": False, "error": str(exc), "checked": checked, "created": created, "skipped_recent": skipped_recent, "skipped_replied": skipped_replied, "skipped_dup": skipped_dup, "cancelled": cancelled_late, "errors": errors + 1}
    except Exception as exc:
        logger.warning("Follow-up run failed user=%s: %s", user_id, exc)
        return {"ok": False, "error": str(exc)[:300], "checked": checked, "created": created, "skipped_recent": skipped_recent, "skipped_replied": skipped_replied, "skipped_dup": skipped_dup, "cancelled": cancelled_late, "errors": errors + 1}


def regenerate_followup_draft(
    settings: Settings,
    box: SecretBox,
    session_factory,
    user_id: str,
    followup_id: str,
    gmail_service_override=None,
) -> Dict[str, Any]:
    """Regenerate a single follow-up draft and update it in Gmail Drafts (never sends)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    with tenant_session(session_factory, user_id) as db:
        fu = db.execute(
            select(FollowUpDraft).where(FollowUpDraft.id == followup_id, FollowUpDraft.user_id == user_id)
        ).scalar_one_or_none()
        if not fu:
            return {"ok": False, "status_code": 404, "error": "Follow-up draft not found."}
        if fu.status == "cancelled_replied":
            return {"ok": False, "status_code": 409, "error": "HR has already replied to this email — follow-up is cancelled."}

        conn = db.execute(
            select(GmailConnection).where(GmailConnection.user_id == user_id, GmailConnection.is_active.is_(True))
        ).scalar_one_or_none()
        if not conn:
            return {"ok": False, "status_code": 400, "error": "Connect Gmail first."}
        if gmail_service_override is None and GMAIL_COMPOSE_SCOPE not in (conn.scopes or ""):
            return {"ok": False, "status_code": 403, "error": "Missing gmail.compose permission. Reconnect Gmail and allow draft creation."}

        sent = db.execute(
            select(EmailSendHistory).where(EmailSendHistory.id == fu.sent_history_id, EmailSendHistory.user_id == user_id)
        ).scalar_one_or_none()
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user_id)).scalar_one_or_none()
        gmail_svc = gmail_service_override or build_user_gmail_service(settings, box, conn, db)

        days_elapsed = max(1, (now - (_ensure_utc(fu.original_sent_at) or now)).days)
        subj, body, gen_src = generate_followup_content(
            settings=settings,
            company_name=fu.company_name,
            hr_name=fu.hr_name,
            job_role=fu.job_role,
            original_subject=fu.original_subject,
            original_body=sent.body if sent else "",
            days_elapsed=days_elapsed,
            profile=profile,
            cycle_number=fu.cycle_number,
            variation_seed=int(now.timestamp()) % 7 + 1,
        )
        body_html = body_to_safe_html(body)
        try:
            draft_id, draft_msg_id = _create_or_update_gmail_draft(
                gmail_svc=gmail_svc,
                existing_draft_id=fu.gmail_draft_id,
                to_email=fu.hr_email,
                from_email=(conn.gmail_email or "").strip().lower(),
                subject=subj,
                body_text=body,
                body_html=body_html,
                thread_id=fu.gmail_thread_id,
                in_reply_to=fu.original_rfc_message_id,
            )
        except HttpError as exc:
            err = f"Gmail Draft API error (HTTP {getattr(exc.resp, 'status', 0)}): {str(exc)[:260]}"
            fu.status = "error"
            fu.error_message = err
            return {"ok": False, "status_code": 502, "error": err}

        fu.subject = subj
        fu.body = body
        fu.body_html = body_html
        fu.gmail_draft_id = draft_id
        fu.gmail_draft_message_id = draft_msg_id
        fu.generation_source = gen_src
        fu.status = "draft_created"
        fu.error_message = ""
        fu.updated_at = now
        return {"ok": True, "id": fu.id, "subject": subj, "body": body, "gmail_draft_id": draft_id, "generation_source": gen_src}


def mark_followup_not_needed(
    settings: Settings,
    box: SecretBox,
    session_factory,
    user_id: str,
    followup_id: str,
    gmail_service_override=None,
) -> Dict[str, Any]:
    """Mark a follow-up draft as not_needed and best-effort remove the unsent draft from Gmail."""
    with tenant_session(session_factory, user_id) as db:
        fu = db.execute(
            select(FollowUpDraft).where(FollowUpDraft.id == followup_id, FollowUpDraft.user_id == user_id)
        ).scalar_one_or_none()
        if not fu:
            return {"ok": False, "status_code": 404, "error": "Follow-up draft not found."}

        if fu.gmail_draft_id:
            try:
                conn = db.execute(
                    select(GmailConnection).where(GmailConnection.user_id == user_id, GmailConnection.is_active.is_(True))
                ).scalar_one_or_none()
                if gmail_service_override is not None or (conn and GMAIL_COMPOSE_SCOPE in (conn.scopes or "")):
                    svc = gmail_service_override or build_user_gmail_service(settings, box, conn, db)
                    svc.users().drafts().delete(userId="me", id=fu.gmail_draft_id).execute()
            except Exception:
                # Best-effort only — user may already have deleted it in Gmail
                pass

        fu.status = "not_needed"
        fu.error_message = ""
        fu.updated_at = datetime.datetime.now(datetime.timezone.utc)
        return {"ok": True, "id": fu.id, "status": "not_needed"}


def generate_followups_for_all_users(settings: Settings, box: SecretBox, session_factory) -> None:
    """Scheduled daily job across all users with active Gmail and followup_enabled=True."""
    with system_session(session_factory) as db:
        conns = db.execute(select(GmailConnection.user_id).where(GmailConnection.is_active.is_(True))).scalars().all()
        disabled = set(
            db.execute(select(UserSetting.user_id).where(UserSetting.followup_enabled.is_(False))).scalars().all()
        )
    for uid in conns:
        if uid in disabled:
            continue
        generate_followups_for_user(settings, box, session_factory, uid)
