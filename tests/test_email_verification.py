"""Comprehensive tests for end-to-end Email Verification (OTP + Link Token + Brevo + Security)."""

from __future__ import annotations

import datetime
import os
import pathlib
import re
import shutil
import tempfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from saas.db import system_session
from saas.main import create_app
from saas.models import EmailVerificationToken, User
from saas.security import rate_limiter


@pytest.fixture()
def verify_app():
    rate_limiter._hits.clear()
    td = tempfile.mkdtemp()
    os.environ["APP_ENV"] = "development"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SECRET_KEY"] = "test-verify-secret-32-bytes-long-abc"
    os.environ["TOKEN_ENCRYPTION_KEY"] = "test-verify-enc-32-bytes-long-xyz"
    os.environ["BREVO_API_KEY"] = ""
    os.environ["RESEND_API_KEY"] = ""
    os.environ["SMTP_USER"] = ""
    os.environ["SMTP_APP_PASSWORD"] = ""
    os.environ["SMTP_FROM_EMAIL"] = ""
    db_path = pathlib.Path(td) / "verify.db"
    app = create_app(database_url_override=f"sqlite:///{db_path.as_posix()}")
    yield app
    app.state.engine.dispose()
    shutil.rmtree(td, ignore_errors=True)
    rate_limiter._hits.clear()


def test_signup_without_provider_reports_honest_failure(verify_app):
    c = TestClient(verify_app)
    csrf = c.get("/api/spa/csrf").json()["csrf_token"]
    r = c.post(
        "/api/spa/auth/signup",
        json={"full_name": "No Provider", "email": "noprov@example.com", "password": "Password123!", "confirm_password": "Password123!"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email_sent"] is False
    assert body["delivery_status"] == "failed_not_configured"
    assert "otp" not in body and "token" not in body

    with system_session(verify_app.state.session_factory) as db:
        tok = db.execute(select(EmailVerificationToken)).scalar_one()
        assert tok.delivery_status == "failed_not_configured"
        assert tok.otp_hash and len(tok.otp_hash) == 64


def test_otp_full_lifecycle_security_cooldown_attempts_expiry_and_reuse(verify_app):
    sent_messages = []

    def _fake_send(settings, to_email, name, verify_url, otp_code=""):
        sent_messages.append({"to": to_email, "url": verify_url, "otp": otp_code})
        return True, "accepted_brevo:msg-123"

    c = TestClient(verify_app)
    csrf = c.get("/api/spa/csrf").json()["csrf_token"]

    with patch("saas.routes.spa_api.send_verification_email", side_effect=_fake_send), patch("saas.routes.spa_api.send_welcome_email") as mock_welcome:
        # 1. Signup triggers verification email with OTP & link; never exposes secrets in response
        su = c.post(
            "/api/spa/auth/signup",
            json={"full_name": "OTP User", "email": "otpuser@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            headers={"X-CSRF-Token": csrf},
        )
        assert su.status_code == 201
        data = su.json()
        assert data["email_sent"] is True and data["delivery_status"] == "accepted_brevo"
        assert len(sent_messages) == 1
        first_otp = sent_messages[0]["otp"]
        assert re.fullmatch(r"\d{6}", first_otp)
        assert first_otp not in str(data)

        # Stored strictly hashed
        with system_session(verify_app.state.session_factory) as db:
            tok = db.execute(select(EmailVerificationToken)).scalar_one()
            assert tok.otp_hash != first_otp
            assert tok.provider_message_id == "msg-123"

        # 2. Unverified account CANNOT log in
        lg_unver = c.post("/api/spa/auth/login", json={"email": "otpuser@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf})
        assert lg_unver.status_code == 403

        # 3. Resend immediately is BLOCKED by 60s cooldown
        rs_block = c.post("/api/spa/auth/resend-verification", json={"email": "otpuser@example.com"}, headers={"X-CSRF-Token": csrf})
        assert rs_block.status_code == 429

        # 4. Wrong OTP increments failed_attempts; 5th wrong attempt locks/invalidates code!
        wrong = "000000" if first_otp != "000000" else "999999"
        for i in range(4):
            bad = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": wrong}, headers={"X-CSRF-Token": csrf})
            assert bad.status_code == 400
        locked = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": wrong}, headers={"X-CSRF-Token": csrf})
        assert locked.status_code == 429

        # Even the real OTP is now rejected because code was invalidated after 5 misses
        after_lock = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": first_otp}, headers={"X-CSRF-Token": csrf})
        assert after_lock.status_code == 400

        # 5. Backdate token created_at to simulate cooldown passing -> Resend works & issues fresh OTP
        with system_session(verify_app.state.session_factory) as db:
            t = db.execute(select(EmailVerificationToken)).scalar_one()
            t.created_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=90)
        rs_ok = c.post("/api/spa/auth/resend-verification", json={"email": "otpuser@example.com"}, headers={"X-CSRF-Token": csrf})
        assert rs_ok.status_code == 200 and len(sent_messages) == 2
        second_otp = sent_messages[1]["otp"]

        # 6. Expired OTP rejected
        with system_session(verify_app.state.session_factory) as db:
            latest = db.execute(select(EmailVerificationToken).where(EmailVerificationToken.used_at.is_(None))).scalar_one()
            latest.otp_expires_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
        exp = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": second_otp}, headers={"X-CSRF-Token": csrf})
        assert exp.status_code == 400 and "expired" in exp.json()["detail"].lower()

        # 7. Resend again (past cooldown) -> Correct OTP verifies account!
        with system_session(verify_app.state.session_factory) as db:
            for row in db.execute(select(EmailVerificationToken)).scalars().all():
                row.created_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=90)
        assert c.post("/api/spa/auth/resend-verification", json={"email": "otpuser@example.com"}, headers={"X-CSRF-Token": csrf}).status_code == 200
        third_otp = sent_messages[2]["otp"]

        ok_ver = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": third_otp}, headers={"X-CSRF-Token": csrf})
        assert ok_ver.status_code == 200
        assert mock_welcome.called

        # 8. Reused OTP is rejected
        reused = c.post("/api/spa/auth/verify-otp", json={"email": "otpuser@example.com", "otp": third_otp}, headers={"X-CSRF-Token": csrf})
        assert reused.status_code == 400

        # 9. Verified account CAN log in!
        lg_ok = c.post("/api/spa/auth/login", json={"email": "otpuser@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf})
        assert lg_ok.status_code == 200

        # 10. Anti-enumeration on unknown email resend
        anon_rs = c.post("/api/spa/auth/resend-verification", json={"email": "nobody@example.com"}, headers={"X-CSRF-Token": csrf})
        assert anon_rs.status_code == 200 and "If an unverified account exists" in anon_rs.json()["message"]


def test_magic_verification_link_lifecycle_and_prod_url_guard(verify_app):
    from urllib.parse import parse_qs, urlparse
    from saas.config import load_settings
    from saas.mailer import send_verification_email

    captured_payloads = []

    def _fake_platform_email(settings, to_email, subject, text_body, html_body):
        captured_payloads.append({"to": to_email, "subject": subject, "text": text_body, "html": html_body})
        return True, "accepted_brevo:magic-1"

    c = TestClient(verify_app)
    csrf = c.get("/api/spa/csrf").json()["csrf_token"]

    with patch("saas.mailer.send_platform_email", side_effect=_fake_platform_email):
        su = c.post(
            "/api/spa/auth/signup",
            json={"full_name": "Magic Link User", "email": "magic@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            headers={"X-CSRF-Token": csrf},
        )
        assert su.status_code == 201
        assert su.json()["link_expires_minutes"] == 30
        assert len(captured_payloads) == 1
        mail = captured_payloads[0]
        assert mail["subject"] == "Verify Your HR Connect AI Account"
        assert "Verify Email Address" in mail["html"]
        assert "/verify-email?token=" in mail["text"]
        assert "/verify-email?token=" in mail["html"]

        # Extract real token from email fallback link
        m = re.search(r"https?://[^\s<>\"]+/verify-email\?token=([A-Za-z0-9_\-]+)", mail["text"])
        assert m, f"Magic link not found in email text: {mail['text']}"
        raw_token = m.group(1)
        assert raw_token not in str(su.json())

        # Unverified cannot login or access protected endpoint
        assert c.post("/api/spa/auth/login", json={"email": "magic@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf}).status_code == 403
        assert c.get("/api/spa/me").status_code == 401

        # Invalid token rejected
        assert c.post("/api/spa/auth/verify-email", json={"token": "tampered-invalid-token-1234567890"}).status_code == 400

        # Valid magic link verifies account
        ok = c.post("/api/spa/auth/verify-email", json={"token": raw_token})
        assert ok.status_code == 200

        # Reused link rejected
        reused = c.post("/api/spa/auth/verify-email", json={"token": raw_token})
        assert reused.status_code == 400

        # Verified user can log in
        lg = c.post("/api/spa/auth/login", json={"email": "magic@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf})
        assert lg.status_code == 200

        # Expired magic link rejected (> 30 min)
        su2 = c.post(
            "/api/spa/auth/signup",
            json={"full_name": "Expired User", "email": "expired-link@example.com", "password": "Password123!", "confirm_password": "Password123!"},
            headers={"X-CSRF-Token": csrf},
        )
        assert su2.status_code == 201
        m2 = re.search(r"https?://[^\s<>\"]+/verify-email\?token=([A-Za-z0-9_\-]+)", captured_payloads[-1]["text"])
        tok2 = m2.group(1)
        with system_session(verify_app.state.session_factory) as db:
            u2 = db.execute(select(User).where(User.email == "expired-link@example.com")).scalar_one()
            t2 = db.execute(select(EmailVerificationToken).where(EmailVerificationToken.user_id == u2.id)).scalar_one()
            t2.expires_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
        assert c.post("/api/spa/auth/verify-email", json={"token": tok2}).status_code == 400

    # Production guard: never hardcode localhost in production!
    with patch.dict(os.environ, {"APP_ENV": "production", "SECRET_KEY": "prod-test-secret-key", "TOKEN_ENCRYPTION_KEY": "prod-test-enc-key", "APP_BASE_URL": "https://hr-connect-ai.onrender.com", "FRONTEND_URL": "http://localhost:5173"}):
        prod_s = load_settings()
        assert "localhost" not in prod_s.frontend_url
        assert prod_s.frontend_url == "https://hr-connect-ai.onrender.com"
