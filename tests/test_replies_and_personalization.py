"""Tests for Feature 1 (HR Email Reply Tracking) & Feature 2 (Company-Wise Personalized Emails)."""

from __future__ import annotations

import base64
import datetime
import os
import pathlib
import shutil
import tempfile
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from saas.crypto import SecretBox
from saas.db import system_session
from saas.main import create_app
from saas.models import EmailSendHistory, EmailSyncHistory, GmailConnection, GmailThread, HRContact, HRReply, User
from saas.oauth import build_user_gmail_service
from saas.reply_tracker import sync_user_replies

VALID_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


class _FakeGmailSvc:
    """Minimal Gmail API v1 stub returning realistic message payloads."""

    def __init__(self, messages_by_id: dict[str, dict], history_id: str = "9001"):
        self._msgs = messages_by_id
        self._hid = history_id

    def users(self):
        return self

    def getProfile(self, userId="me"):
        return _Exec({"historyId": self._hid})

    def history(self):
        return self

    def messages(self):
        return self

    def list(self, userId="me", q="", maxResults=50, startHistoryId=None, historyTypes=None):
        if startHistoryId is not None:
            return _Exec({"historyId": self._hid, "history": [{"messagesAdded": [{"message": {"id": mid, "labelIds": ["INBOX"]}} for mid in self._msgs]}]})
        return _Exec({"messages": [{"id": mid} for mid in self._msgs]})

    def get(self, userId="me", id="", format="full"):
        return _Exec(self._msgs[id])


class _Exec:
    def __init__(self, payload):
        self._p = payload

    def execute(self):
        return self._p


@pytest.fixture()
def app_ctx():
    td = tempfile.mkdtemp()
    os.environ["APP_ENV"] = "development"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SECRET_KEY"] = "test-replies-secret-32-bytes-long-abc"
    os.environ["TOKEN_ENCRYPTION_KEY"] = "test-replies-enc-32-bytes-long-xyz"
    os.environ["GEMINI_API_KEY"] = ""
    os.environ["GOOGLE_CLIENT_ID"] = "fake-client-id"
    os.environ["GOOGLE_CLIENT_SECRET"] = "fake-client-secret"
    db_path = pathlib.Path(td) / "replies.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    app = create_app(database_url_override=db_url)
    yield app, db_url
    app.state.engine.dispose()
    shutil.rmtree(td, ignore_errors=True)


def _create_logged_in(app, name: str, email: str):
    c = TestClient(app)
    c.get("/signup")
    csrf = c.cookies.get("hc_csrf", "")
    c.post("/signup", data={"full_name": name, "email": email, "password": "Password123!", "confirm_password": "Password123!", "csrf_token": csrf}, follow_redirects=False)
    with system_session(app.state.session_factory) as db:
        u = db.execute(select(User).where(User.email == email.lower())).scalar_one()
        u.is_verified = True
        uid = u.id
    r = c.post("/login", data={"email": email, "password": "Password123!", "csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    return c, uid, csrf


def test_company_wise_unique_personalized_emails(app_ctx):
    app, _ = app_ctx
    c, _, csrf = _create_logged_in(app, "Jeetu Yadav", "jeetu@example.com")

    c.post("/api/profile", json={
        "full_name": "Jeetu Yadav",
        "institution": "NIT Jalandhar",
        "degree": "B.Tech",
        "branch": "CSE",
        "skills": "Python, FastAPI, React, PostgreSQL, Docker, Kubernetes",
        "projects": "HR Connect AI — multi-tenant FastAPI SaaS\nPayFlow — distributed payments API",
        "linkedin_url": "https://linkedin.com/in/jeetu",
        "github_url": "https://github.com/jeetu",
    }, headers={"X-CSRF-Token": csrf})

    rid = c.post("/api/resumes", files={"file": ("resume.pdf", VALID_PDF, "application/pdf")}, headers={"X-CSRF-Token": csrf}).json()["id"]

    comps = [
        ("AlphaCloud", "hr@alphacloud.io", "https://alphacloud.io", "Backend Intern", "Looking for FastAPI, Docker, Kubernetes experience."),
        ("BetaFin", "recruiter@betafin.com", "https://betafin.com", "Full Stack Intern", "Building fintech dashboards with React and PostgreSQL."),
        ("GammaAI", "talent@gammaai.dev", "https://gammaai.dev", "Python Engineer Intern", "API pipelines and Python automation."),
    ]
    for name, em, web, role, jd in comps:
        resp = c.post("/api/contacts", json={"company_name": name, "hr_email": em, "company_website": web, "job_role": role, "job_description": jd, "resume_id": rid}, headers={"X-CSRF-Token": csrf})
        assert resp.status_code == 201

    gen = c.post("/api/drafts/generate-batch", json={"contact_ids": [], "tone": "professional"}, headers={"X-CSRF-Token": csrf})
    assert gen.status_code == 200 and gen.json()["generated"] == 3

    table = c.get("/api/drafts").json()["drafts"]
    assert len(table) == 3
    subjects = {row["subject"] for row in table}
    assert len(subjects) == 3, f"Expected 3 unique subjects, got: {subjects}"
    assert all(row["personalization_status"] == "Generated" and row["approved"] is False for row in table)

    bodies = set()
    for row in table:
        d = c.get(f"/api/drafts/{row['contact_id']}").json()
        assert row["company_name"] in d["body"]
        assert "Google Kubernetes invented" not in d["body"]  # zero fabrication
        bodies.add(d["body"])
    assert len(bodies) == 3


def test_reply_tracking_matching_dedup_read_isolation_and_restart(app_ctx):
    app, db_url = app_ctx
    ca, uid_a, csrf_a = _create_logged_in(app, "User A", "ua@example.com")
    cb, uid_b, csrf_b = _create_logged_in(app, "User B", "ub@example.com")
    box: SecretBox = app.state.secret_box

    # User A has connected Gmail + 3 sent emails covering threadId, In-Reply-To, and References
    c1 = ca.post("/api/contacts", json={"company_name": "Acme Tech", "hr_name": "Priya", "hr_email": "priya@acme.com"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c2 = ca.post("/api/contacts", json={"company_name": "Nova Labs", "hr_name": "Rahul", "hr_email": "rahul@novalabs.io"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c3 = ca.post("/api/contacts", json={"company_name": "ZetaSoft", "hr_email": "jobs@zetasoft.com"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]

    with system_session(app.state.session_factory) as db:
        db.add(GmailConnection(user_id=uid_a, gmail_email="ua@gmail.com", encrypted_refresh_token=box.encrypt_str("rt-a"), scopes="https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly"))
        h1 = EmailSendHistory(user_id=uid_a, contact_id=c1, company_name="Acme Tech", recipient_email="priya@acme.com", normalized_email="priya@acme.com", subject="App Acme", body="Original Acme body", send_mode="live", status="Sent", gmail_message_id="sent-1", gmail_thread_id="thr-acme", rfc_message_id="<sent1@mail.gmail.com>")
        h2 = EmailSendHistory(user_id=uid_a, contact_id=c2, company_name="Nova Labs", recipient_email="rahul@novalabs.io", normalized_email="rahul@novalabs.io", subject="App Nova", body="Original Nova body", send_mode="live", status="Sent", gmail_message_id="sent-2", gmail_thread_id="thr-nova", rfc_message_id="<sent2@mail.gmail.com>")
        h3 = EmailSendHistory(user_id=uid_a, contact_id=c3, company_name="ZetaSoft", recipient_email="jobs@zetasoft.com", normalized_email="jobs@zetasoft.com", subject="App Zeta", body="Original Zeta body", send_mode="live", status="Sent", gmail_message_id="sent-3", gmail_thread_id="thr-zeta", rfc_message_id="<sent3@mail.gmail.com>")
        db.add_all([h1, h2, h3]); db.flush()
        db.add(GmailThread(user_id=uid_a, contact_id=c1, sent_history_id=h1.id, gmail_thread_id="thr-acme", subject="App Acme"))

    fake_msgs = {
        # Match 1: threadId + Interview Scheduled
        "rep-1": {
            "id": "rep-1", "threadId": "thr-acme", "internalDate": "1798800000000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "From", "value": "Priya <priya@acme.com>"}, {"name": "Subject", "value": "Re: App Acme"}],
                "body": {"data": _b64("Hi Jeetu, we would like to schedule a call for an interview tomorrow!")},
            },
        },
        # Match 2: In-Reply-To + Resume Requested
        "rep-2": {
            "id": "rep-2", "threadId": "thr-other-1", "internalDate": "1798800100000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "From", "value": "rahul@novalabs.io"}, {"name": "In-Reply-To", "value": "<sent2@mail.gmail.com>"}, {"name": "Subject", "value": "Re: App Nova"}],
                "body": {"data": _b64("Could you please send your updated resume PDF?")},
            },
        },
        # Match 3: References + Rejected
        "rep-3": {
            "id": "rep-3", "threadId": "thr-other-2", "internalDate": "1798800200000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "From", "value": "jobs@zetasoft.com"}, {"name": "References", "value": "<old@x> <sent3@mail.gmail.com>"}, {"name": "Subject", "value": "Re: App Zeta"}],
                "body": {"data": _b64("Unfortunately we are not moving forward with your application.")},
            },
        },
        # Unrelated spam/newsletter — MUST be ignored!
        "spam-1": {
            "id": "spam-1", "threadId": "thr-spam", "internalDate": "1798800300000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "From", "value": "news@random.org"}, {"name": "Subject", "value": "Weekly digest"}],
                "body": {"data": _b64("Unsubscribe anytime.")},
            },
        },
    }

    fake_svc = _FakeGmailSvc(fake_msgs, history_id="9050")
    res1 = sync_user_replies(app.state.settings, box, app.state.session_factory, uid_a, sync_type="manual", gmail_service_override=fake_svc)
    assert res1["ok"] is True and res1["replies_found"] == 3

    # Re-running sync MUST NOT store duplicate replies!
    res2 = sync_user_replies(app.state.settings, box, app.state.session_factory, uid_a, sync_type="background", gmail_service_override=fake_svc)
    assert res2["ok"] is True and res2["replies_found"] == 0

    # Check contact status updated to "HR Replied"
    clist = {c["id"]: c for c in ca.get("/api/contacts").json()["contacts"]}
    assert clist[c1]["status"] == "HR Replied"
    assert clist[c2]["status"] == "HR Replied"
    assert clist[c3]["status"] == "HR Replied"

    # Check categories & unread count
    rep_data = ca.get("/api/replies").json()
    assert rep_data["unread_total"] == 3
    by_email = {r["hr_email"]: r for r in rep_data["replies"]}
    assert by_email["priya@acme.com"]["category"] == "Interview Scheduled"
    assert by_email["priya@acme.com"]["matched_by"] == "thread_id"
    assert by_email["rahul@novalabs.io"]["category"] == "Resume Requested"
    assert by_email["rahul@novalabs.io"]["matched_by"] == "in_reply_to"
    assert by_email["jobs@zetasoft.com"]["category"] == "Rejected"
    assert by_email["jobs@zetasoft.com"]["matched_by"] == "references"

    # Opening an unread reply marks it as Read!
    r1_id = by_email["priya@acme.com"]["id"]
    detail = ca.get(f"/api/replies/{r1_id}").json()
    assert detail["is_read"] is True and "Original Acme body" in detail["original_body"]
    assert ca.get("/api/replies").json()["unread_total"] == 2

    # User B CANNOT see or open User A's replies or sync history!
    assert cb.get("/api/replies").json()["replies"] == []
    assert cb.get(f"/api/replies/{r1_id}").status_code == 404
    assert cb.post(f"/api/replies/{r1_id}/read", json={"is_read": False}, headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert cb.get("/api/sync/history").json()["runs"] == []

    # Simulate backend RESTART — replies, history_id, and sync history remain persisted!
    restarted_app = create_app(database_url_override=db_url)
    try:
        with system_session(restarted_app.state.session_factory) as db:
            conn_after = db.execute(select(GmailConnection).where(GmailConnection.user_id == uid_a)).scalar_one()
            assert conn_after.last_history_id == "9050"
            assert db.execute(select(HRReply).where(HRReply.user_id == uid_a)).scalars().all().__len__() == 3
            assert db.execute(select(EmailSyncHistory).where(EmailSyncHistory.user_id == uid_a)).scalars().all().__len__() == 2
    finally:
        restarted_app.state.engine.dispose()


def test_expired_oauth_token_refresh(app_ctx):
    app, _ = app_ctx
    _, uid, _ = _create_logged_in(app, "Refresh User", "ref@example.com")
    box: SecretBox = app.state.secret_box
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)

    with system_session(app.state.session_factory) as db:
        conn = GmailConnection(
            user_id=uid,
            gmail_email="ref@gmail.com",
            encrypted_access_token=box.encrypt_str("old-expired-token"),
            encrypted_refresh_token=box.encrypt_str("valid-refresh-token"),
            scopes="https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly",
            token_expiry=past,
            is_active=True,
        )
        db.add(conn); db.flush()

        with patch("saas.oauth.Credentials.refresh") as mock_refresh, patch("saas.oauth.build") as mock_build:
            def _fake_refresh(_req):
                pass
            mock_refresh.side_effect = _fake_refresh
            mock_build.return_value = MagicMock()
            build_user_gmail_service(app.state.settings, box, conn, db)
            assert mock_refresh.called


def test_batch_approve_preserves_unique_emails_and_approvals_page(app_ctx):
    app, _ = app_ctx
    ca, _, csrf_a = _create_logged_in(app, "User A", "appr-a@example.com")
    cb, _, csrf_b = _create_logged_in(app, "User B", "appr-b@example.com")

    # Unauthenticated redirect check
    anon = TestClient(app)
    assert anon.get("/approvals", follow_redirects=False).status_code == 302
    assert anon.get("/preview", follow_redirects=False).status_code == 302

    # Authenticated page renders
    assert ca.get("/approvals").status_code == 200
    assert ca.get("/preview").status_code == 200

    rid = ca.post("/api/resumes", files={"file": ("r.pdf", VALID_PDF, "application/pdf")}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c1 = ca.post("/api/contacts", json={"company_name": "Alpha", "hr_email": "hr@alpha.io", "job_role": "Backend Intern", "resume_id": rid}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c2 = ca.post("/api/contacts", json={"company_name": "Beta", "hr_email": "hr@beta.io", "job_role": "Frontend Intern", "resume_id": rid}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c3_nopdf = ca.post("/api/contacts", json={"company_name": "Gamma", "hr_email": "hr@gamma.io", "job_role": "Data Intern"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    c4_nodraft = ca.post("/api/contacts", json={"company_name": "Delta", "hr_email": "hr@delta.io", "resume_id": rid}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    # First uploaded resume auto-becomes default, so explicitly clear c3's resume to test missing_pdf guard
    with system_session(app.state.session_factory) as db:
        g_row = db.execute(select(HRContact).where(HRContact.id == c3_nopdf)).scalar_one()
        g_row.resume_id = None

    # Give c1, c2, c3 unique drafts; leave c4 with no draft
    ca.post("/api/drafts/generate-batch", json={"contact_ids": [c1, c2, c3_nopdf], "tone": "professional"}, headers={"X-CSRF-Token": csrf_a})
    before = {
        cid: (ca.get(f"/api/drafts/{cid}").json()["subject"], ca.get(f"/api/drafts/{cid}").json()["body"])
        for cid in (c1, c2)
    }
    assert before[c1][0] != before[c2][0] and before[c1][1] != before[c2][1]

    # Bulk approve ALL ready contacts — must NOT overwrite subject/body!
    res = ca.post("/api/drafts/approve-batch", json={"contact_ids": [], "approve": True}, headers={"X-CSRF-Token": csrf_a}).json()
    assert res["ok"] is True
    assert res["approved"] == 2
    assert res["missing_pdf"] == 1
    assert res["missing_draft"] == 1

    # Verify EXACT unique subjects & bodies were preserved untouched
    after = {
        cid: ca.get(f"/api/drafts/{cid}").json()
        for cid in (c1, c2)
    }
    assert after[c1]["approved"] is True and after[c2]["approved"] is True
    assert (after[c1]["subject"], after[c1]["body"]) == before[c1]
    assert (after[c2]["subject"], after[c2]["body"]) == before[c2]

    # Cross-user isolation: User B cannot approve/unapprove User A's contacts
    rb = cb.post("/api/drafts/approve-batch", json={"contact_ids": [c1, c2], "approve": False}, headers={"X-CSRF-Token": csrf_b}).json()
    assert rb["unapproved"] == 0
    assert ca.get(f"/api/drafts/{c1}").json()["approved"] is True

    # User A can unapprove cleanly without losing unique text
    ru = ca.post("/api/drafts/approve-batch", json={"contact_ids": [c1], "approve": False}, headers={"X-CSRF-Token": csrf_a}).json()
    assert ru["unapproved"] == 1
    d1_un = ca.get(f"/api/drafts/{c1}").json()
    assert d1_un["approved"] is False
    assert (d1_un["subject"], d1_un["body"]) == before[c1]
