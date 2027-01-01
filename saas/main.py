"""HR Connect AI — Multi-Tenant FastAPI SaaS Application Entry Point with Background Reply Sync."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from saas.config import load_settings
from saas.crypto import SecretBox, SignedTokenCodec
from saas.db import build_engine, init_database, make_session_factory
from saas.followup_service import generate_followups_for_all_users
from saas.reply_tracker import sync_all_connected_users
from saas.routes import api as api_routes
from saas.routes import auth as auth_routes
from saas.routes import pages as page_routes
from saas.routes import spa_api as spa_api_routes
from saas.security import ensure_csrf_cookie, resolve_authenticated_user

SAAS_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


def create_app(database_url_override: str | None = None) -> FastAPI:
    settings = load_settings()
    if database_url_override:
        from dataclasses import replace
        settings = replace(settings, database_url=database_url_override, enable_background_sync=False, enable_daily_followup_job=False)

    engine = build_engine(settings.database_url)
    init_database(engine)
    session_factory = make_session_factory(engine)
    secret_box = SecretBox(settings.token_encryption_key)
    stop_event = threading.Event()

    def _poll_loop() -> None:
        # Initial gentle delay so server health check completes immediately
        if stop_event.wait(25):
            return
        while not stop_event.is_set():
            try:
                sync_all_connected_users(settings, secret_box, session_factory)
            except Exception as exc:
                logger.warning("Background reply sync cycle error: %s", exc)
            if stop_event.wait(settings.sync_interval_seconds):
                break

    def _followup_loop() -> None:
        # Gentle startup delay; then checks daily (default 86400s) for 5+ day unreplied emails
        if stop_event.wait(60):
            return
        while not stop_event.is_set():
            try:
                generate_followups_for_all_users(settings, secret_box, session_factory)
            except Exception as exc:
                logger.warning("Daily follow-up draft cycle error: %s", exc)
            if stop_event.wait(settings.followup_job_interval_seconds):
                break

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.enable_background_sync:
            threading.Thread(target=_poll_loop, name="gmail-reply-sync", daemon=True).start()
            logger.info("Background Gmail reply sync enabled (interval=%ds).", settings.sync_interval_seconds)
        if settings.enable_daily_followup_job:
            threading.Thread(target=_followup_loop, name="gmail-followup-daily", daemon=True).start()
            logger.info("Daily Gmail follow-up draft job enabled (interval=%ds).", settings.followup_job_interval_seconds)
        yield
        stop_event.set()

    app = FastAPI(title=settings.app_name, docs_url=None if settings.is_prod else "/docs", redoc_url=None, lifespan=lifespan)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.secret_box = secret_box
    app.state.token_codec = SignedTokenCodec(settings.secret_key)
    app.state.templates = Jinja2Templates(directory=str(SAAS_DIR / "templates"))

    app.add_middleware(SecurityHeadersMiddleware)
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.mount("/static", StaticFiles(directory=str(SAAS_DIR / "static")), name="static")

    # Same-origin React SPA serving (preserves saas/templates/ & saas/static/ intact as fallback!)
    spa_dist = SAAS_DIR.parent / "frontend" / "dist"
    spa_index = spa_dist / "index.html"
    spa_assets = spa_dist / "assets"
    if spa_assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(spa_assets)), name="spa_assets")

    if spa_index.is_file():
        spa_public_paths = (
            "/",
            "/login",
            "/signup",
            "/forgot-password",
            "/reset-password",
            "/verify-email",
            "/resend-verification",
        )
        spa_protected_paths = (
            "/dashboard",
            "/contacts",
            "/resumes",
            "/generator",
            "/composer",
            "/preview",
            "/approvals",
            "/campaigns",
            "/send-center",
            "/sent-emails",
            "/replies",
            "/follow-ups",
            "/templates",
            "/analytics",
            "/gmail",
            "/profile",
            "/settings",
        )

        def _serve_spa_public(request: Request):
            resp = FileResponse(str(spa_index), media_type="text/html", headers={"Cache-Control": "no-cache"})
            ensure_csrf_cookie(request, resp, request.app.state.settings)
            return resp

        def _serve_spa_protected(request: Request):
            if not resolve_authenticated_user(request):
                return RedirectResponse(url="/login", status_code=302)
            resp = FileResponse(str(spa_index), media_type="text/html", headers={"Cache-Control": "no-cache"})
            ensure_csrf_cookie(request, resp, request.app.state.settings)
            return resp

        for _route_path in spa_public_paths:
            app.add_api_route(_route_path, _serve_spa_public, methods=["GET"], include_in_schema=False)
        for _route_path in spa_protected_paths:
            app.add_api_route(_route_path, _serve_spa_protected, methods=["GET"], include_in_schema=False)

    app.include_router(auth_routes.router)
    app.include_router(page_routes.router)
    app.include_router(api_routes.router)
    app.include_router(spa_api_routes.router)

    @app.get("/_stcore/health")
    def compat_health():
        return JSONResponse({"status": "ok"})

    @app.get("/healthz")
    def healthz():
        return JSONResponse({"status": "ok", "db": engine.dialect.name})

    return app


app = create_app()
