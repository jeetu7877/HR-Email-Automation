"""Real Gmail API HR Reply Tracking, Thread/Header Matching, AI Classification, and Sync History.

Security & honesty guarantees:
- Only reads messages from the authenticated user's own connected Gmail (gmail.readonly scope).
- Never fabricates replies or notifications.
- Never automatically replies to any HR email.
- Deduplicates replies permanently via UNIQUE (user_id, gmail_message_id).
- Records every sync run (success or error) persistently in email_sync_history.
"""

from __future__ import annotations

import base64
import datetime
import email.utils
import html
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from googleapiclient.errors import HttpError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from saas.config import Settings
from saas.crypto import SecretBox
from saas.db import system_session, tenant_session
from saas.models import (
    EmailSendHistory,
    EmailSyncHistory,
    GmailConnection,
    GmailThread,
    HRContact,
    HRReply,
    ReplyClassification,
)
from saas.oauth import OAuthError, build_user_gmail_service

logger = logging.getLogger(__name__)

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
VALID_CATEGORIES = ("Interested", "Interview Scheduled", "Resume Requested", "Rejected", "Other")
_EMAIL_ADDR_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _extract_email(raw_header: str) -> str:
    _, addr = email.utils.parseaddr(raw_header or "")
    if addr and "@" in addr:
        return addr.strip().lower()
    m = _EMAIL_ADDR_RE.search(raw_header or "")
    return m.group(0).lower() if m else ""


def _parse_received_dt(date_header: str, internal_date_ms: str | int | None = None) -> datetime.datetime:
    if date_header:
        try:
            dt = email.utils.parsedate_to_datetime(date_header)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(datetime.timezone.utc)
        except Exception:
            pass
    if internal_date_ms:
        try:
            return datetime.datetime.fromtimestamp(int(internal_date_ms) / 1000.0, tz=datetime.timezone.utc)
        except Exception:
            pass
    return datetime.datetime.now(datetime.timezone.utc)


def _decode_b64url(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * ((4 - len(data) % 4) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_message_body(payload: Dict[str, Any]) -> str:
    """Recursively extract readable plain text (or stripped HTML fallback) from Gmail payload."""
    if not payload:
        return ""
    mime = (payload.get("mimeType") or "").lower()
    body_data = (payload.get("body") or {}).get("data", "")

    if mime == "text/plain" and body_data:
        return _decode_b64url(body_data).strip()

    parts = payload.get("parts") or []
    plain_chunks: List[str] = []
    html_chunks: List[str] = []

    def _walk(node: Dict[str, Any]) -> None:
        m = (node.get("mimeType") or "").lower()
        d = (node.get("body") or {}).get("data", "")
        if m == "text/plain" and d:
            plain_chunks.append(_decode_b64url(d))
        elif m == "text/html" and d:
            html_chunks.append(_decode_b64url(d))
        for sub in node.get("parts") or []:
            _walk(sub)

    for p in parts:
        _walk(p)

    if plain_chunks:
        return "\n".join(plain_chunks).strip()
    if html_chunks:
        raw_html = "\n".join(html_chunks)
        raw_html = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
        text_out = _HTML_TAG_RE.sub(" ", raw_html)
        return re.sub(r"\s+", " ", html.unescape(text_out)).strip()
    if body_data:
        raw = _decode_b64url(body_data)
        return re.sub(r"\s+", " ", html.unescape(_HTML_TAG_RE.sub(" ", raw))).strip()
    return ""


def _headers_map(payload: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for h in (payload or {}).get("headers") or []:
        name = str(h.get("name", "")).strip().lower()
        if name:
            out[name] = str(h.get("value", "")).strip()
    return out


def classify_hr_reply(settings: Settings, subject: str, body: str) -> Tuple[str, str, str]:
    """Classify an HR reply into a standard outreach category + concise summary.

    Uses Gemini API when GEMINI_API_KEY is configured; falls back cleanly to a deterministic
    keyword classifier so classification works reliably even without an AI key.
    """
    clean_body = (body or "").strip()[:3000]
    clean_subj = (subject or "").strip()[:300]

    if settings.gemini_api_key and (clean_body or clean_subj):
        prompt = (
            "Classify this HR/recruiter email reply into EXACTLY ONE category from:\n"
            "Interested | Interview Scheduled | Resume Requested | Rejected | Other\n\n"
            "And write ONE short factual English summary sentence (max 25 words) describing what HR said.\n"
            "Return strict JSON only: {\"category\": \"...\", \"summary\": \"...\"}\n\n"
            f"Subject: {clean_subj}\nReply:\n{clean_body[:1800]}"
        )
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
            if resp.status_code == 200:
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.DOTALL).strip()
                parsed = json.loads(txt)
                cat = str(parsed.get("category", "Other")).strip()
                if cat not in VALID_CATEGORIES:
                    cat = "Other"
                summ = str(parsed.get("summary", "")).strip()[:280]
                if summ:
                    return cat, summ, "gemini_ai"
        except Exception as exc:
            logger.debug("Gemini reply classification fell back to rules: %s", exc)

    # Deterministic, truthful keyword classifier
    low = f"{clean_subj}\n{clean_body}".lower()
    if any(k in low for k in ("interview", "schedule a call", "technical round", "zoom", "google meet", "calendar invite", "available for a call", "slot", "screening call")):
        cat = "Interview Scheduled"
        summ = "HR mentioned scheduling an interview or call."
    elif any(k in low for k in ("unfortunately", "not moving forward", "other candidates", "regret to inform", "position has been filled", "rejected", "unable to proceed", "not a fit", "no openings")):
        cat = "Rejected"
        summ = "HR indicated they are not moving forward or have no matching opening."
    elif any(k in low for k in ("updated resume", "send your resume", "attach your cv", "share your resume", "latest resume", "share your cv", "send cv")):
        cat = "Resume Requested"
        summ = "HR requested your resume or CV."
    elif any(k in low for k in ("interested", "impressed", "love to connect", "discuss further", "let's connect", "next steps", "shortlisted", "great profile", "good fit", "forward your profile")):
        cat = "Interested"
        summ = "HR expressed interest and suggested next steps."
    else:
        cat = "Other"
        first_line = next((ln.strip() for ln in clean_body.splitlines() if ln.strip() and not ln.strip().startswith(">")), "")
        summ = (first_line[:160] + ("…" if len(first_line) > 160 else "")) or "Reply received from HR contact."
    return cat, summ, "rule_based"


def match_sent_email(
    thread_id: str,
    in_reply_to: str,
    references: str,
    sender_email: str,
    sent_by_thread: Dict[str, EmailSendHistory],
    sent_by_rfc_id: Dict[str, EmailSendHistory],
    sent_by_sender: Dict[str, EmailSendHistory],
    thread_map: Dict[str, GmailThread],
) -> Tuple[Optional[EmailSendHistory], str]:
    """Match an incoming email strictly against THIS user's previously sent outreach."""
    if thread_id and thread_id in sent_by_thread:
        return sent_by_thread[thread_id], "thread_id"
    if thread_id and thread_id in thread_map and thread_map[thread_id].sent_history_id:
        for h in sent_by_thread.values():
            if h.id == thread_map[thread_id].sent_history_id:
                return h, "thread_id"
    if in_reply_to:
        clean_irt = in_reply_to.strip().lower()
        if clean_irt in sent_by_rfc_id:
            return sent_by_rfc_id[clean_irt], "in_reply_to"
    if references:
        for ref in references.split():
            clean_ref = ref.strip().lower()
            if clean_ref in sent_by_rfc_id:
                return sent_by_rfc_id[clean_ref], "references"
    if sender_email and sender_email in sent_by_sender:
        return sent_by_sender[sender_email], "sender_email"
    return None, ""


def _fetch_message_ids_for_sync(gmail_svc, last_history_id: str) -> Tuple[List[str], str]:
    """Fetch candidate incoming message IDs using Gmail History API when available, else recent inbox poll."""
    new_history_id = last_history_id
    try:
        profile = gmail_svc.users().getProfile(userId="me").execute()
        latest_hid = str(profile.get("historyId", "") or "")
    except HttpError:
        latest_hid = ""

    if last_history_id:
        try:
            ids: List[str] = []
            hist_resp = (
                gmail_svc.users()
                .history()
                .list(userId="me", startHistoryId=last_history_id, historyTypes=["messageAdded"])
                .execute()
            )
            for rec in hist_resp.get("history") or []:
                for added in rec.get("messagesAdded") or []:
                    msg = added.get("message") or {}
                    mid = msg.get("id")
                    labels = msg.get("labelIds") or []
                    if mid and "SENT" not in labels:
                        ids.append(mid)
            return list(dict.fromkeys(ids)), str(hist_resp.get("historyId") or latest_hid or last_history_id)
        except HttpError as exc:
            # Expired historyId (404) -> cleanly fall back to recent inbox list
            if getattr(exc.resp, "status", 0) != 404:
                raise

    listed = gmail_svc.users().messages().list(userId="me", q="in:inbox -from:me", maxResults=50).execute()
    ids = [m["id"] for m in (listed.get("messages") or []) if m.get("id")]
    return ids, (latest_hid or last_history_id)


def sync_user_replies(
    settings: Settings,
    box: SecretBox,
    session_factory,
    user_id: str,
    sync_type: str = "manual",
    gmail_service_override=None,
) -> Dict[str, Any]:
    """Synchronize incoming HR replies strictly for ONE user and persist state in DB."""
    started = datetime.datetime.now(datetime.timezone.utc)
    checked = 0
    found = 0
    error_msg = ""

    try:
        with tenant_session(session_factory, user_id) as db:
            conn = db.execute(
                select(GmailConnection).where(GmailConnection.user_id == user_id, GmailConnection.is_active.is_(True))
            ).scalar_one_or_none()
            if not conn:
                return {"ok": False, "status": "skipped", "messages_checked": 0, "replies_found": 0, "error": "Gmail not connected."}
            if gmail_service_override is None and GMAIL_READONLY_SCOPE not in (conn.scopes or ""):
                err = "Missing Gmail read permission (gmail.readonly). Click Reconnect Gmail and check the 'Read your email' permission box."
                conn.last_sync_error = err
                db.add(EmailSyncHistory(user_id=user_id, sync_type=sync_type, status="error", messages_checked=0, replies_found=0, error_message=err, started_at=started, finished_at=datetime.datetime.now(datetime.timezone.utc)))
                return {"ok": False, "status": "error", "messages_checked": 0, "replies_found": 0, "error": err}

            gmail_svc = gmail_service_override or build_user_gmail_service(settings, box, conn, db)
            my_gmail = (conn.gmail_email or "").strip().lower()
            prev_hid = conn.last_history_id or ""

            # Load THIS user's sent outreach indexes for fast matching
            sent_rows = db.execute(
                select(EmailSendHistory)
                .where(EmailSendHistory.user_id == user_id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Sent")
                .order_by(EmailSendHistory.sent_at.desc())
            ).scalars().all()
            if not sent_rows:
                conn.last_synced_at = datetime.datetime.now(datetime.timezone.utc)
                conn.last_sync_error = ""
                db.add(EmailSyncHistory(user_id=user_id, sync_type=sync_type, status="success", messages_checked=0, replies_found=0, started_at=started, finished_at=datetime.datetime.now(datetime.timezone.utc)))
                return {"ok": True, "status": "success", "messages_checked": 0, "replies_found": 0, "error": ""}

            sent_by_thread: Dict[str, EmailSendHistory] = {}
            sent_by_rfc_id: Dict[str, EmailSendHistory] = {}
            sent_by_sender: Dict[str, EmailSendHistory] = {}
            for h in sent_rows:
                if h.gmail_thread_id and h.gmail_thread_id not in sent_by_thread:
                    sent_by_thread[h.gmail_thread_id] = h
                if h.rfc_message_id and h.rfc_message_id.lower() not in sent_by_rfc_id:
                    sent_by_rfc_id[h.rfc_message_id.lower()] = h
                if h.normalized_email and h.normalized_email not in sent_by_sender:
                    sent_by_sender[h.normalized_email] = h

            threads = db.execute(select(GmailThread).where(GmailThread.user_id == user_id)).scalars().all()
            thread_map = {t.gmail_thread_id: t for t in threads}

            existing_msg_ids = set(
                db.execute(select(HRReply.gmail_message_id).where(HRReply.user_id == user_id)).scalars().all()
            )
            contacts_by_id = {
                c.id: c for c in db.execute(select(HRContact).where(HRContact.user_id == user_id)).scalars().all()
            }

            msg_ids, new_hid = _fetch_message_ids_for_sync(gmail_svc, prev_hid)
            for mid in msg_ids:
                if mid in existing_msg_ids:
                    continue
                checked += 1
                try:
                    msg = gmail_svc.users().messages().get(userId="me", id=mid, format="full").execute()
                except HttpError:
                    continue
                payload = msg.get("payload") or {}
                hdrs = _headers_map(payload)
                sender_email = _extract_email(hdrs.get("from", ""))
                if not sender_email or (my_gmail and sender_email == my_gmail):
                    continue
                thread_id = str(msg.get("threadId", "") or "")
                in_reply_to = hdrs.get("in-reply-to", "")
                references = hdrs.get("references", "")

                matched, matched_by = match_sent_email(
                    thread_id, in_reply_to, references, sender_email,
                    sent_by_thread, sent_by_rfc_id, sent_by_sender, thread_map,
                )
                if not matched:
                    continue

                reply_subj = hdrs.get("subject", "") or f"Re: {matched.subject}"
                reply_body = _extract_message_body(payload)
                received_at = _parse_received_dt(hdrs.get("date", ""), msg.get("internalDate"))
                contact = contacts_by_id.get(matched.contact_id) if matched.contact_id else None
                cat, summary, cls_src = classify_hr_reply(settings, reply_subj, reply_body)

                try:
                    with db.begin_nested():
                        rep = HRReply(
                            user_id=user_id,
                            contact_id=matched.contact_id,
                            sent_history_id=matched.id,
                            company_name=(contact.company_name if contact else matched.company_name)[:200],
                            hr_name=(contact.hr_name if contact else "")[:160],
                            hr_email=sender_email,
                            gmail_message_id=mid,
                            gmail_thread_id=thread_id,
                            in_reply_to=in_reply_to[:320],
                            references_header=references[:2000],
                            subject=reply_subj[:350],
                            reply_body=reply_body,
                            original_subject=matched.subject[:350],
                            original_body=matched.body,
                            category=cat,
                            summary=summary,
                            matched_by=matched_by,
                            is_read=False,
                            received_at=received_at,
                        )
                        db.add(rep)
                        db.flush()
                        db.add(ReplyClassification(user_id=user_id, reply_id=rep.id, category=cat, summary=summary, source=cls_src))
                        if contact:
                            contact.status = "HR Replied"
                        if thread_id and thread_id in thread_map:
                            thread_map[thread_id].last_message_at = received_at
                        # Auto-cancel any pending/active follow-up drafts for this email/thread/contact!
                        from saas.followup_service import cancel_pending_followups_for_reply
                        cancel_pending_followups_for_reply(db, user_id, matched.id, matched.contact_id, thread_id)
                        existing_msg_ids.add(mid)
                        found += 1
                except IntegrityError:
                    # Already stored — duplicate safely ignored!
                    continue

            now = datetime.datetime.now(datetime.timezone.utc)
            conn.last_synced_at = now
            conn.last_sync_error = ""
            if new_hid:
                conn.last_history_id = new_hid
            db.add(
                EmailSyncHistory(
                    user_id=user_id,
                    sync_type=sync_type,
                    status="success",
                    messages_checked=checked,
                    replies_found=found,
                    started_at=started,
                    finished_at=now,
                )
            )
        return {"ok": True, "status": "success", "messages_checked": checked, "replies_found": found, "error": ""}
    except (OAuthError, HttpError, Exception) as exc:
        error_msg = str(exc)[:500]
        logger.warning("Reply sync error user=%s: %s", user_id, error_msg)
        try:
            with tenant_session(session_factory, user_id) as db:
                conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user_id)).scalar_one_or_none()
                if conn:
                    conn.last_sync_error = error_msg
                db.add(
                    EmailSyncHistory(
                        user_id=user_id,
                        sync_type=sync_type,
                        status="error",
                        messages_checked=checked,
                        replies_found=found,
                        error_message=error_msg,
                        started_at=started,
                        finished_at=datetime.datetime.now(datetime.timezone.utc),
                    )
                )
        except Exception:
            pass
        return {"ok": False, "status": "error", "messages_checked": checked, "replies_found": found, "error": error_msg}


def sync_all_connected_users(settings: Settings, box: SecretBox, session_factory) -> None:
    """Background polling cycle across all users with active Gmail read access & sync enabled."""
    with system_session(session_factory) as db:
        user_ids = list(
            db.execute(
                select(GmailConnection.user_id).where(
                    GmailConnection.is_active.is_(True),
                    GmailConnection.sync_enabled.is_(True),
                )
            ).scalars().all()
        )
    for uid in user_ids:
        sync_user_replies(settings, box, session_factory, uid, sync_type="background")
