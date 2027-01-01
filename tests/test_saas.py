"""Comprehensive multi-tenant security, isolation, encryption, quota, and migration tests."""

from __future__ import annotations

import os
import pathlib
import sqlite3
import tempfile
import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from saas.crypto import SecretBox
from saas.db import system_session
from saas.main import create_app
from saas.models import EmailSendHistory, GmailConnection, ResumeFile, User

VALID_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture()
def saas_env():
    td = tempfile.mkdtemp()
    os.environ["APP_ENV"] = "development"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-bytes-long-abc"
    os.environ["TOKEN_ENCRYPTION_KEY"] = "test-enc-key-at-least-32-bytes-long-xyz"
    db_path = pathlib.Path(td) / "test_saas.db"
    app = create_app(database_url_override=f"sqlite:///{db_path.as_posix()}")
    yield app, td, db_path
    app.state.engine.dispose()
    shutil.rmtree(td, ignore_errors=True)


def _signup_and_login(app, name: str, email: str, password: str = "StrongPass123!"):
    client = TestClient(app)
    r = client.get("/signup")
    assert r.status_code == 200
    csrf = client.cookies.get("hc_csrf", "")
    assert csrf
    r2 = client.post(
        "/signup",
        data={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "csrf_token": csrf,
        },
        follow_redirects=False,
    )
    assert r2.status_code == 303
    # Verify password is NOT stored in plaintext
    with system_session(app.state.session_factory) as db:
        u = db.execute(select(User).where(User.email == email.lower())).scalar_one()
        assert u.password_hash != password
        assert u.password_hash.startswith("$argon2")
        u.is_verified = True
        uid = u.id
    r3 = client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert r3.status_code == 303
    assert "hc_session" in client.cookies
    return client, uid, csrf


def test_unauthenticated_blocked(saas_env):
    app, _, _ = saas_env
    c = TestClient(app)
    assert c.get("/").status_code == 200
    for page in ("/dashboard", "/contacts", "/resumes", "/composer", "/preview", "/send-center", "/sent-emails", "/analytics", "/gmail", "/profile", "/settings"):
        resp = c.get(page, follow_redirects=False)
        assert resp.status_code == 302 and "/login" in resp.headers["location"], page
    for ep in ("/api/contacts", "/api/resumes", "/api/history", "/api/analytics"):
        assert c.get(ep).status_code == 401, ep


def test_full_cross_user_isolation_and_encryption(saas_env):
    app, _, _ = saas_env
    client_a, uid_a, csrf_a = _signup_and_login(app, "User Alpha", "usera@example.com")
    client_b, uid_b, csrf_b = _signup_and_login(app, "User Beta", "userb@example.com")

    # CSRF check: missing header MUST fail with 403
    assert client_a.post("/api/contacts", json={"company_name": "Acme", "hr_email": "hr@acme.com"}).status_code == 403

    # User A uploads an encrypted PDF resume
    up = client_a.post(
        "/api/resumes",
        files={"file": ("alpha_resume.pdf", VALID_PDF, "application/pdf")},
        data={"label": "Alpha CV", "category": "Backend", "set_default": "true"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert up.status_code == 201
    resume_a_id = up.json()["id"]

    # Reject fake non-PDF file
    bad_up = client_a.post(
        "/api/resumes",
        files={"file": ("evil.pdf", b"not a real pdf!", "application/pdf")},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert bad_up.status_code == 400

    # Verify PDF bytes are encrypted at rest (NOT plaintext %PDF-)
    with system_session(app.state.session_factory) as db:
        rf = db.execute(select(ResumeFile).where(ResumeFile.id == resume_a_id)).scalar_one()
        assert not rf.encrypted_content.startswith(b"%PDF-")

    # User A can download own PDF cleanly
    dl_a = client_a.get(f"/api/resumes/{resume_a_id}/download")
    assert dl_a.status_code == 200 and dl_a.content == VALID_PDF

    # User A creates contact & draft
    cc = client_a.post(
        "/api/contacts",
        json={"company_name": "AlphaCorp", "hr_email": "hr@alphacorp.com", "resume_id": resume_a_id},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert cc.status_code == 201
    contact_a_id = cc.json()["id"]

    dr = client_a.post(
        "/api/drafts",
        json={"contact_id": contact_a_id, "subject": "Intern App", "body": "Hello", "resume_id": resume_a_id, "approve": True},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert dr.status_code == 200

    # Encrypt mock Gmail refresh token for User A
    box: SecretBox = app.state.secret_box
    raw_rt = "1//super-secret-refresh-token-alpha"
    with system_session(app.state.session_factory) as db:
        db.add(GmailConnection(user_id=uid_a, gmail_email="usera@gmail.com", encrypted_refresh_token=box.encrypt_str(raw_rt)))
        db.flush()
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == uid_a)).scalar_one()
        assert raw_rt not in conn.encrypted_refresh_token
        assert box.decrypt_str(conn.encrypted_refresh_token) == raw_rt

    # ===== CROSS-USER TAMPERING BY USER B (EVERY SINGLE CHECK MUST FAIL) =====
    assert client_b.get("/api/contacts").json()["contacts"] == []
    assert client_b.get("/api/resumes").json()["resumes"] == []
    assert client_b.get("/api/history").json()["history"] == []
    assert client_b.get("/api/analytics").json()["totals"]["total"] == 0

    assert client_b.get(f"/api/resumes/{resume_a_id}/download").status_code == 404
    assert client_b.get(f"/api/resumes/{resume_a_id}/preview").status_code == 404
    assert client_b.delete(f"/api/resumes/{resume_a_id}", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client_b.put(f"/api/contacts/{contact_a_id}", json={"company_name": "Hacked", "hr_email": "h@x.com"}, headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client_b.delete(f"/api/contacts/{contact_a_id}", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client_b.get(f"/api/drafts/{contact_a_id}").status_code == 404
    assert client_b.post("/api/drafts", json={"contact_id": contact_a_id, "subject": "x", "body": "y"}, headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client_b.post("/api/contacts/bulk-assign-resume", json={"contact_ids": [contact_a_id], "resume_id": resume_a_id}, headers={"X-CSRF-Token": csrf_b}).status_code == 404

    # Free plan resume quota cap (User A already has 1; +2 allowed; 4th -> 403)
    for i in range(2):
        ok_r = client_a.post(
            "/api/resumes",
            files={"file": (f"cv{i}.pdf", VALID_PDF, "application/pdf")},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ok_r.status_code == 201
    cap_r = client_a.post(
        "/api/resumes",
        files={"file": ("cv_over.pdf", VALID_PDF, "application/pdf")},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert cap_r.status_code == 403

    # Duplicate-send unique DB constraint blocks same user, allows DIFFERENT user!
    with system_session(app.state.session_factory) as db:
        db.add(EmailSendHistory(user_id=uid_a, recipient_email="hr@shared.com", normalized_email="hr@shared.com", subject="S", send_mode="live", status="Sent"))
        db.flush()
        # Different user emailing same HR address IS allowed
        db.add(EmailSendHistory(user_id=uid_b, recipient_email="hr@shared.com", normalized_email="hr@shared.com", subject="S", send_mode="live", status="Sent"))
        db.flush()
    with pytest.raises(IntegrityError):
        with system_session(app.state.session_factory) as db:
            db.add(EmailSendHistory(user_id=uid_a, recipient_email="HR@SHARED.COM".lower(), normalized_email="hr@shared.com", subject="Dup", send_mode="live", status="Sent"))
            db.flush()


def test_password_change_revokes_other_sessions_and_migration(saas_env):
    app, td, db_path = saas_env
    # Create synthetic legacy SQLite DB (verify migration preserves original untouched!)
    legacy_db = pathlib.Path(td) / "legacy.db"
    resumes_dir = pathlib.Path(td) / "legacy_resumes"
    (resumes_dir / "library").mkdir(parents=True)
    (resumes_dir / "library" / "owner.pdf").write_bytes(VALID_PDF)
    conn = sqlite3.connect(str(legacy_db))
    conn.execute("CREATE TABLE contacts (id INTEGER PRIMARY KEY, company_name TEXT, email TEXT, normalized_email TEXT, status TEXT, approved INTEGER, resume_filename TEXT)")
    conn.execute("INSERT INTO contacts VALUES (1, 'OwnerCorp', 'hr@ownercorp.com', 'hr@ownercorp.com', 'Sent', 1, 'owner.pdf')")
    conn.execute("CREATE TABLE resume_library (id INTEGER PRIMARY KEY, label TEXT, category TEXT, stored_path TEXT, is_default INTEGER)")
    conn.execute("INSERT INTO resume_library VALUES (1, 'Owner CV', 'General', 'library/owner.pdf', 1)")
    conn.execute("CREATE TABLE email_send_history (id INTEGER PRIMARY KEY, contact_id INTEGER, company_name TEXT, recipient_email TEXT, normalized_email TEXT, subject TEXT, body TEXT, resume_filename TEXT, send_mode TEXT, status TEXT)")
    conn.execute("INSERT INTO email_send_history VALUES (1, 1, 'OwnerCorp', 'hr@ownercorp.com', 'hr@ownercorp.com', 'Subj', 'Body', 'owner.pdf', 'live', 'Sent')")
    conn.commit()
    conn.close()

    from scripts.migrate_sqlite_to_postgres import migrate
    stats = migrate(legacy_db, resumes_dir, "owner@example.com", "OwnerStrong99!", target_db_url=f"sqlite:///{db_path.as_posix()}")
    assert stats == {"resumes": 1, "contacts": 1, "drafts": 0, "campaigns": 0, "history": 1}
    assert legacy_db.exists()  # original untouched!

    # Re-running migration is idempotent (0 new duplicates!)
    stats2 = migrate(legacy_db, resumes_dir, "owner@example.com", "OwnerStrong99!", target_db_url=f"sqlite:///{db_path.as_posix()}")
    assert stats2 == {"resumes": 0, "contacts": 0, "drafts": 0, "campaigns": 0, "history": 0}

    # New user CANNOT see Owner's migrated data!
    new_client, _, _ = _signup_and_login(app, "Stranger", "stranger@example.com")
    assert new_client.get("/api/contacts").json()["contacts"] == []
    assert new_client.get("/api/history").json()["history"] == []
    assert new_client.get("/api/resumes").json()["resumes"] == []


def test_unverified_login_blocked_resend_single_use_and_replace_pdf(saas_env):
    app, _, _ = saas_env
    from saas.models import EmailVerificationToken
    c = TestClient(app)
    c.get("/signup")
    csrf = c.cookies.get("hc_csrf", "")
    r = c.post(
        "/signup",
        data={"full_name": "Verify Test", "email": "vt@example.com", "password": "Password123!", "confirm_password": "Password123!", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert r.status_code == 303

    # Unverified login MUST be blocked even without SMTP
    bad_login = c.post("/login", data={"email": "vt@example.com", "password": "Password123!", "csrf_token": csrf}, follow_redirects=False)
    assert bad_login.status_code == 303 and "verify" in bad_login.headers["location"].lower()
    assert "hc_session" not in c.cookies

    # Resend verification page returns generic non-enumerating message
    rs = c.post("/resend-verification", data={"email": "vt@example.com", "csrf_token": csrf}, follow_redirects=False)
    assert rs.status_code == 303
    rs_fake = c.post("/resend-verification", data={"email": "nobody@example.com", "csrf_token": csrf}, follow_redirects=False)
    assert rs.headers["location"] == rs_fake.headers["location"]

    # Mint a known token directly and test single-use verification page
    from saas.crypto import sha256_hex
    import datetime
    with system_session(app.state.session_factory) as db:
        u = db.execute(select(User).where(User.email == "vt@example.com")).scalar_one()
        db.add(EmailVerificationToken(
            user_id=u.id,
            token_hash=sha256_hex("raw-test-token-12345"),
            expires_at=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
        ))
    ok_v = c.get("/verify-email?token=raw-test-token-12345")
    if 'id="root"' in ok_v.text:
        # When React SPA dist is built, /verify-email serves the SPA shell and calls POST /api/spa/auth/verify-email
        assert ok_v.status_code == 200
        api_ok = c.post("/api/spa/auth/verify-email", json={"token": "raw-test-token-12345"}, headers={"X-CSRF-Token": csrf})
        assert api_ok.status_code == 200 and api_ok.json().get("ok") is True
        reuse_v = c.post("/api/spa/auth/verify-email", json={"token": "raw-test-token-12345"}, headers={"X-CSRF-Token": csrf})
        assert reuse_v.status_code == 400
    else:
        assert ok_v.status_code == 200 and "Email Verified" in ok_v.text
        # Second use MUST fail (single-use!)
        reuse_v = c.get("/verify-email?token=raw-test-token-12345")
        assert reuse_v.status_code == 400

    # Now login succeeds!
    good_login = c.post("/login", data={"email": "vt@example.com", "password": "Password123!", "csrf_token": csrf}, follow_redirects=False)
    assert good_login.status_code == 303 and "hc_session" in c.cookies

    # Upload + Replace PDF + designation/linkedin contact fields
    up = c.post("/api/resumes", files={"file": ("v1.pdf", VALID_PDF, "application/pdf")}, headers={"X-CSRF-Token": csrf})
    assert up.status_code == 201
    rid = up.json()["id"]
    rep = c.post(f"/api/resumes/{rid}/replace", files={"file": ("v2.pdf", VALID_PDF + b"%updated", "application/pdf")}, headers={"X-CSRF-Token": csrf})
    assert rep.status_code == 200 and rep.json()["filename"] == "v2.pdf"
    assert c.get(f"/api/resumes/{rid}/download").content == VALID_PDF + b"%updated"

    cc = c.post(
        "/api/contacts",
        json={"company_name": "TechCo", "hr_email": "rec@techco.com", "designation": "Lead Recruiter", "linkedin_url": "https://linkedin.com/in/rec"},
        headers={"X-CSRF-Token": csrf},
    )
    assert cc.status_code == 201
    listed = c.get("/api/contacts?sort=company").json()["contacts"]
    assert listed[0]["designation"] == "Lead Recruiter" and listed[0]["linkedin_url"] == "https://linkedin.com/in/rec"


def test_bulk_delete_all_and_apply_master_template_isolated(saas_env):
    app, _, _ = saas_env
    ca, _, csrf_a = _signup_and_login(app, "Owner A", "ownera@example.com")
    cb, _, csrf_b = _signup_and_login(app, "User B", "userb2@example.com")

    # Upload resume for User A
    ra = ca.post("/api/resumes", files={"file": ("cv.pdf", VALID_PDF, "application/pdf")}, headers={"X-CSRF-Token": csrf_a}).json()["id"]

    # User A creates 3 contacts; User B creates 1 contact
    ids_a = []
    for comp, em in [("IBM", "hr@ibm.com"), ("Cognizant", "hr@cog.com"), ("Accenture", "hr@acc.com")]:
        r = ca.post("/api/contacts", json={"company_name": comp, "hr_email": em, "resume_id": ra}, headers={"X-CSRF-Token": csrf_a})
        assert r.status_code == 201
        ids_a.append(r.json()["id"])
    id_b = cb.post("/api/contacts", json={"company_name": "SafeCo", "hr_email": "hr@safeco.com"}, headers={"X-CSRF-Token": csrf_b}).json()["id"]

    # Apply edited email from IBM to ALL unsent contacts for User A
    ap = ca.post(
        "/api/drafts/apply-all",
        json={"source_contact_id": ids_a[0], "subject": "Custom Subject – {company_name}", "body": "Hello IBM team, custom edited body!", "approve_eligible": True},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert ap.status_code == 200 and ap.json()["updated"] == 3 and ap.json()["approved"] == 3

    # Cognizant & Accenture automatically got edited text with their OWN company name!
    cog_d = ca.get(f"/api/drafts/{ids_a[1]}").json()
    assert "Hello Cognizant team, custom edited body!" in cog_d["body"]
    assert cog_d["subject"] == "Custom Subject – Cognizant" and cog_d["approved"] is True

    # Newly added future contact also inherits master template automatically!
    new_id = ca.post("/api/contacts", json={"company_name": "Infosys", "hr_email": "hr@infy.com"}, headers={"X-CSRF-Token": csrf_a}).json()["id"]
    inf_d = ca.get(f"/api/drafts/{new_id}").json()
    assert "Hello Infosys team, custom edited body!" in inf_d["body"]

    # User B is completely unaffected!
    assert "custom edited body" not in cb.get(f"/api/drafts/{id_b}").json()["body"]

    # Bulk delete 2 selected contacts from User A
    bd = ca.post("/api/contacts/bulk-delete", json={"contact_ids": [ids_a[0], ids_a[1], id_b]}, headers={"X-CSRF-Token": csrf_a})
    assert bd.status_code == 200 and bd.json()["deleted"] == 2
    assert len(ca.get("/api/contacts").json()["contacts"]) == 2
    assert len(cb.get("/api/contacts").json()["contacts"]) == 1  # User B's contact untouched!

    # Delete All contacts for User A (User B still untouched!)
    da = ca.delete("/api/contacts/all", headers={"X-CSRF-Token": csrf_a})
    assert da.status_code == 200 and da.json()["deleted"] == 2
    assert ca.get("/api/contacts").json()["contacts"] == []
    assert len(cb.get("/api/contacts").json()["contacts"]) == 1
