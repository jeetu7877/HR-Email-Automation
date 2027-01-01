"""Tests for Automated Follow-up Draft Generation (Gmail Drafts API + Threading + Reply Auto-Cancel)."""

from __future__ import annotations

import base64
import datetime
import email
from email.header import decode_header, make_header
import os
import pathlib
import shutil
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from saas.crypto import SecretBox
from saas.db import system_session
from saas.followup_service import (
    generate_followups_for_user,
    mark_followup_not_needed,
    regenerate_followup_draft,
)
from saas.main import create_app
from saas.models import EmailSendHistory, FollowUpDraft, GmailConnection, HRContact, HRReply, User
from saas.reply_tracker import sync_user_replies


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


class _Exec:
    def __init__(self, payload):
        self._p = payload

    def execute(self):
        return self._p


class _FakeGmailDraftsSvc:
    """Fake Gmail API v1 service supporting drafts, threads, messages, and history (forbids send!)."""

    def __init__(self, threads_by_id=None, messages_by_id=None):
        self.created_drafts = []
        self.updated_drafts = []
        self.deleted_drafts = []
        self._threads = threads_by_id or {}
        self._msgs = messages_by_id or {}

    def users(self):
        return self

    def drafts(self):
        return self

    def threads(self):
        return self

    def messages(self):
        return self

    def history(self):
        return self

    def getProfile(self, userId="me"):
        return _Exec({"historyId": "7001"})

    def create(self, userId="me", body=None):
        did = f"draft-{len(self.created_drafts) + 1}"
        self.created_drafts.append({"id": did, "body": body})
        return _Exec({"id": did, "message": {"id": f"dmsg-{did}", "threadId": (body.get("message") or {}).get("threadId", "")}})

    def update(self, userId="me", id="", body=None):
        self.updated_drafts.append({"id": id, "body": body})
        return _Exec({"id": id, "message": {"id": f"dmsg-{id}-upd"}})

    def delete(self, userId="me", id=""):
        self.deleted_drafts.append(id)
        return _Exec({})

    def send(self, *args, **kwargs):
        raise AssertionError("FOLLOW-UP SERVICE MUST NEVER AUTO-SEND EMAILS!")

    def get(self, userId="me", id="", format="full", metadataHeaders=None):
        if id in self._threads:
            return _Exec(self._threads[id])
        return _Exec(self._msgs[id])

    def list(self, userId="me", q="", maxResults=50, startHistoryId=None, historyTypes=None):
        return _Exec({"messages": [{"id": mid} for mid in self._msgs]})


@pytest.fixture()
def app_ctx():
    td = tempfile.mkdtemp()
    os.environ["APP_ENV"] = "development"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SECRET_KEY"] = "test-followup-secret-32-bytes-long-123"
    os.environ["TOKEN_ENCRYPTION_KEY"] = "test-followup-enc-32-bytes-long-456"
    os.environ["GEMINI_API_KEY"] = ""
    os.environ["GOOGLE_CLIENT_ID"] = "fake-cid"
    os.environ["GOOGLE_CLIENT_SECRET"] = "fake-sec"
    from saas.security import rate_limiter
    rate_limiter._hits.clear()
    db_path = pathlib.Path(td) / "followups.db"
    app = create_app(database_url_override=f"sqlite:///{db_path.as_posix()}")
    yield app
    app.state.engine.dispose()
    shutil.rmtree(td, ignore_errors=True)
    rate_limiter._hits.clear()


def _create_user(app, name: str, em: str):
    c = TestClient(app)
    c.get("/signup")
    csrf = c.cookies.get("hc_csrf", "")
    c.post("/signup", data={"full_name": name, "email": em, "password": "Password123!", "confirm_password": "Password123!", "csrf_token": csrf}, follow_redirects=False)
    with system_session(app.state.session_factory) as db:
        u = db.execute(select(User).where(User.email == em.lower())).scalar_one()
        u.is_verified = True
        uid = u.id
    assert c.post("/login", data={"email": em, "password": "Password123!", "csrf_token": csrf}, follow_redirects=False).status_code == 303
    return c, uid, csrf


def test_followup_eligibility_threading_dedup_and_late_reply(app_ctx):
    app = app_ctx
    ca, uid_a, csrf_a = _create_user(app, "Jeetu Yadav", "fu-a@example.com")
    cb, _, csrf_b = _create_user(app, "Other User", "fu-b@example.com")
    box: SecretBox = app.state.secret_box
    now = datetime.datetime.now(datetime.timezone.utc)

    # Unauth checks
    anon = TestClient(app)
    assert anon.get("/follow-ups", follow_redirects=False).status_code == 302
    assert anon.get("/api/followups").status_code == 401
    assert ca.get("/follow-ups").status_code == 200

    # Create 4 contacts:
    # c_old: 7 days old, no reply -> ELIGIBLE
    # c_recent: 2 days old, no reply -> SKIP (recent)
    # c_db_replied: 8 days old, already in HRReply -> SKIP (replied)
    # c_live_replied: 9 days old, reply only in Gmail thread -> SKIP (live thread check!)
    c_old = ca.post("/api/contacts", json={"company_name": "Acme Corp", "hr_name": "Priya", "hr_email": "priya@acme.io", "job_role": "Backend Intern"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c_rec = ca.post("/api/contacts", json={"company_name": "Recent Labs", "hr_email": "hr@recent.io"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c_rep = ca.post("/api/contacts", json={"company_name": "Replied Inc", "hr_email": "jobs@replied.io"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c_thr = ca.post("/api/contacts", json={"company_name": "ThreadReplied", "hr_email": "talent@thrrep.io"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]

    with system_session(app.state.session_factory) as db:
        db.add(GmailConnection(
            user_id=uid_a,
            gmail_email="jeetu@gmail.com",
            encrypted_refresh_token=box.encrypt_str("rt-a"),
            scopes="https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.compose https://www.googleapis.com/auth/gmail.readonly",
        ))
        h_old = EmailSendHistory(user_id=uid_a, contact_id=c_old, company_name="Acme Corp", recipient_email="priya@acme.io", normalized_email="priya@acme.io", subject="SWE Intern — Acme", body="Original Acme pitch body.", send_mode="live", status="Sent", gmail_message_id="m-old", gmail_thread_id="thr-old", rfc_message_id="<old1@mail.gmail.com>", sent_at=now - datetime.timedelta(days=7))
        h_rec = EmailSendHistory(user_id=uid_a, contact_id=c_rec, company_name="Recent Labs", recipient_email="hr@recent.io", normalized_email="hr@recent.io", subject="SWE Intern — Recent", body="Original recent body.", send_mode="live", status="Sent", gmail_message_id="m-rec", gmail_thread_id="thr-rec", rfc_message_id="<rec1@mail.gmail.com>", sent_at=now - datetime.timedelta(days=2))
        h_rep = EmailSendHistory(user_id=uid_a, contact_id=c_rep, company_name="Replied Inc", recipient_email="jobs@replied.io", normalized_email="jobs@replied.io", subject="SWE Intern — Replied", body="Original replied body.", send_mode="live", status="Sent", gmail_message_id="m-rep", gmail_thread_id="thr-rep", rfc_message_id="<rep1@mail.gmail.com>", sent_at=now - datetime.timedelta(days=8))
        h_thr = EmailSendHistory(user_id=uid_a, contact_id=c_thr, company_name="ThreadReplied", recipient_email="talent@thrrep.io", normalized_email="talent@thrrep.io", subject="SWE Intern — Thr", body="Original thr body.", send_mode="live", status="Sent", gmail_message_id="m-thr", gmail_thread_id="thr-live-rep", rfc_message_id="<thr1@mail.gmail.com>", sent_at=now - datetime.timedelta(days=9))
        db.add_all([h_old, h_rec, h_rep, h_thr]); db.flush()
        db.add(HRReply(user_id=uid_a, contact_id=c_rep, sent_history_id=h_rep.id, company_name="Replied Inc", hr_email="jobs@replied.io", gmail_message_id="in-1", gmail_thread_id="thr-rep", subject="Re: SWE Intern", reply_body="Thanks, let's chat."))

    # Fake Gmail thread for thr-live-rep contains an external reply; thr-old has only our sent message
    threads = {
        "thr-old": {"id": "thr-old", "messages": [{"id": "m-old", "labelIds": ["SENT"], "payload": {"headers": [{"name": "From", "value": "jeetu@gmail.com"}]}}]},
        "thr-live-rep": {"id": "thr-live-rep", "messages": [
            {"id": "m-thr", "labelIds": ["SENT"], "payload": {"headers": [{"name": "From", "value": "jeetu@gmail.com"}]}},
            {"id": "m-thr-in", "labelIds": ["INBOX"], "payload": {"headers": [{"name": "From", "value": "talent@thrrep.io"}]}},
        ]},
    }
    fake_svc = _FakeGmailDraftsSvc(threads_by_id=threads)

    # 1. Run follow-up check (default 5-day threshold)
    res1 = generate_followups_for_user(app.state.settings, box, app.state.session_factory, uid_a, gmail_service_override=fake_svc)
    assert res1["ok"] is True
    assert res1["created"] == 1
    assert res1["skipped_recent"] == 1
    assert res1["skipped_replied"] == 2
    assert res1["errors"] == 0
    assert len(fake_svc.created_drafts) == 1

    # Verify Gmail Draft threading headers & recipient
    created_payload = fake_svc.created_drafts[0]["body"]["message"]
    assert created_payload["threadId"] == "thr-old"
    raw_bytes = base64.urlsafe_b64decode(created_payload["raw"] + "==")
    parsed_msg = email.message_from_bytes(raw_bytes)
    assert parsed_msg["To"] == "priya@acme.io"
    assert parsed_msg["In-Reply-To"] == "<old1@mail.gmail.com>"
    assert "<old1@mail.gmail.com>" in parsed_msg["References"]
    decoded_subj = str(make_header(decode_header(parsed_msg["Subject"])))
    assert decoded_subj.startswith("Re:")
    assert "Original Acme pitch body." not in parsed_msg.as_string()

    # 2. Duplicate prevention: re-running MUST NOT create a second draft!
    res2 = generate_followups_for_user(app.state.settings, box, app.state.session_factory, uid_a, gmail_service_override=fake_svc)
    assert res2["ok"] is True and res2["created"] == 0 and res2["skipped_dup"] == 1
    assert len(fake_svc.created_drafts) == 1

    # 3. Cross-user isolation
    assert cb.get("/api/followups").json()["followups"] == []
    fu_list = ca.get("/api/followups").json()["followups"]
    assert len(fu_list) == 1
    fu_id = fu_list[0]["id"]
    assert cb.post(f"/api/followups/{fu_id}/dismiss", headers={"X-CSRF-Token": csrf_b}).status_code == 404

    # 4. Regenerate updates the existing Gmail draft
    reg = regenerate_followup_draft(app.state.settings, box, app.state.session_factory, uid_a, fu_id, gmail_service_override=fake_svc)
    assert reg["ok"] is True and len(fake_svc.updated_drafts) == 1

    # 5. Reply arriving AFTER draft creation auto-cancels the follow-up!
    incoming = {
        "late-reply-1": {
            "id": "late-reply-1",
            "threadId": "thr-old",
            "internalDate": "1798805000000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "From", "value": "priya@acme.io"}, {"name": "In-Reply-To", "value": "<old1@mail.gmail.com>"}, {"name": "Subject", "value": "Re: SWE Intern — Acme"}],
                "body": {"data": _b64("Hi Jeetu, happy to schedule a quick interview!")},
            },
        }
    }
    sync_svc = _FakeGmailDraftsSvc(messages_by_id=incoming)
    sres = sync_user_replies(app.state.settings, box, app.state.session_factory, uid_a, sync_type="manual", gmail_service_override=sync_svc)
    assert sres["ok"] is True and sres["replies_found"] == 1

    after = ca.get("/api/followups").json()["followups"]
    assert after[0]["status"] == "cancelled_replied"

    # 6. Configurable delay days (lowering to 1 day makes c_rec eligible!)
    assert ca.patch("/api/followups/settings", json={"followup_enabled": True, "followup_delay_days": 1}, headers={"X-CSRF-Token": csrf_a}).status_code == 200
    res3 = generate_followups_for_user(app.state.settings, box, app.state.session_factory, uid_a, gmail_service_override=fake_svc)
    assert res3["created"] == 1  # c_rec now drafted!
    rec_fu = [x for x in ca.get("/api/followups").json()["followups"] if x["hr_email"] == "hr@recent.io"][0]

    # 7. Mark as Not Needed deletes best-effort draft & sets status
    dm = mark_followup_not_needed(app.state.settings, box, app.state.session_factory, uid_a, rec_fu["id"], gmail_service_override=fake_svc)
    assert dm["ok"] is True and dm["status"] == "not_needed"
    assert rec_fu["gmail_draft_id"] in fake_svc.deleted_drafts
