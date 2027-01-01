"""HR Connect AI — Multi-Tenant FastAPI SaaS Application Entry Point."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from saas.config import load_settings
from saas.crypto import SecretBox, SignedTokenCodec
from saas.db import build_engine, init_database, make_session_factory
from saas.routes import api as api_routes
from saas.routes import auth as auth_routes
from saas.routes import pages as page_routes

SAAS_DIR = Path(__file__).resolve().parent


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
        settings = replace(settings, database_url=database_url_override)

    app = FastAPI(title=settings.app_name, docs_url=None if settings.is_prod else "/docs", redoc_url=None)
    engine = build_engine(settings.database_url)
    init_database(engine)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.secret_box = SecretBox(settings.token_encryption_key)
    app.state.token_codec = SignedTokenCodec(settings.secret_key)
    app.state.templates = Jinja2Templates(directory=str(SAAS_DIR / "templates"))

    app.add_middleware(SecurityHeadersMiddleware)
    app.mount("/static", StaticFiles(directory=str(SAAS_DIR / "static")), name="static")

    app.include_router(auth_routes.router)
    app.include_router(page_routes.router)
    app.include_router(api_routes.router)

    @app.get("/_stcore/health")
    def compat_health():
        return JSONResponse({"status": "ok"})

    @app.get("/healthz")
    def healthz():
        return JSONResponse({"status": "ok", "db": engine.dialect.name})

    return app


app = create_app()
