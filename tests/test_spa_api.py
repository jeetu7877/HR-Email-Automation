"""Regression tests for additive React SPA JSON endpoints (/api/spa/*)."""

from __future__ import annotations

import os
import pathlib
import shutil
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from saas.db import system_session
from saas.main import create_app
from saas.models import User
from saas.security import rate_limiter


@pytest.fixture()
def spa_app():
    td = tempfile.mkdtemp()
    os.environ["APP_ENV"] = "development"
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SECRET_KEY"] = "test-spa-secret-32-bytes-long-abc"
    os.environ["TOKEN_ENCRYPTION_KEY"] = "test-spa-enc-32-bytes-long-xyz"
    db_path = pathlib.Path(td) / "spa.db"
    app = create_app(database_url_override=f"sqlite:///{db_path.as_posix()}")
    yield app
    app.state.engine.dispose()
    shutil.rmtree(td, ignore_errors=True)
    rate_limiter._hits.clear()


def test_spa_auth_dashboard_templates_campaigns_and_analytics(spa_app):
    c = TestClient(spa_app)
    assert c.get("/api/spa/me").status_code == 401
    assert c.get("/api/spa/dashboard").status_code == 401

    csrf = c.get("/api/spa/csrf").json()["csrf_token"]
    assert csrf

    su = c.post(
        "/api/spa/auth/signup",
        json={"full_name": "React User", "email": "react@example.com", "password": "Password123!", "confirm_password": "Password123!"},
        headers={"X-CSRF-Token": csrf},
    )
    assert su.status_code == 201 and su.json()["ok"] is True

    # Unverified login blocked
    assert c.post("/api/spa/auth/login", json={"email": "react@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf}).status_code == 403

    with system_session(spa_app.state.session_factory) as db:
        u = db.execute(select(User).where(User.email == "react@example.com")).scalar_one()
        u.is_verified = True

    lg = c.post("/api/spa/auth/login", json={"email": "react@example.com", "password": "Password123!"}, headers={"X-CSRF-Token": csrf})
    assert lg.status_code == 200 and lg.json()["session"]["user"]["email"] == "react@example.com"

    me = c.get("/api/spa/me").json()
    assert me["user"]["email"] == "react@example.com" and "badges" in me

    dash = c.get("/api/spa/dashboard").json()
    assert dash["stats"]["sent"] == 0 and dash["stats"]["followup_drafts"] == 0

    # Templates CRUD
    tid = c.post("/api/spa/templates", json={"name": "Cold Intro", "subject": "Hello {company_name}", "body": "Hi {hr_name}", "is_default": True}, headers={"X-CSRF-Token": csrf}).json()["id"]
    assert len(c.get("/api/spa/templates").json()["templates"]) == 1
    assert c.put(f"/api/spa/templates/{tid}", json={"name": "Cold Intro v2", "subject": "Hi {company_name}", "body": "Updated", "is_default": True}, headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/spa/templates").json()["templates"][0]["name"] == "Cold Intro v2"
    assert c.delete(f"/api/spa/templates/{tid}", headers={"X-CSRF-Token": csrf}).status_code == 200

    assert c.get("/api/spa/campaigns").json()["campaigns"] == []
    assert c.get("/api/spa/analytics").json()["totals"]["sent"] == 0
    assert len(c.get("/api/spa/account/sessions").json()["sessions"]) == 1

    # Existing legacy Jinja SSR route still works!
    assert c.get("/dashboard").status_code == 200

    assert c.post("/api/spa/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/spa/me").status_code == 401
