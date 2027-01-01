"""Security middleware helpers: HTTP-only cookie sessions, CSRF, rate limiting, and audit logs."""

from __future__ import annotations

import collections
import datetime
import threading
import time
from typing import Deque, Dict, Optional

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from saas.config import Settings
from saas.crypto import constant_time_eq, generate_token, sha256_hex
from saas.db import system_session
from saas.models import AuditLog, User, UserSession

CSRF_COOKIE_NAME = "hc_csrf"


class SlidingWindowLimiter:
    """Thread-safe in-memory sliding-window rate limiter per (scope, key)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = collections.defaultdict(collections.deque)

    def check(self, scope: str, key: str, max_requests: int, window_seconds: int) -> bool:
        bucket_key = f"{scope}:{key}"
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[bucket_key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                return False
            q.append(now)
            return True


rate_limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def enforce_rate_limit(request: Request, scope: str, max_requests: int, window_seconds: int, user_key: str = "") -> None:
    key = user_key or client_ip(request)
    if not rate_limiter.check(scope, key, max_requests, window_seconds):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a moment and try again.",
        )


def ensure_csrf_cookie(request: Request, response: Response, settings: Settings) -> str:
    token = request.cookies.get(CSRF_COOKIE_NAME, "")
    if not token or len(token) < 24:
        token = generate_token(24)
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=token,
            httponly=False,  # JS reads cookie to send in X-CSRF-Token header (double-submit pattern)
            secure=settings.cookie_secure,
            samesite="lax",
            max_age=settings.session_ttl_hours * 3600,
            path="/",
        )
    return token


def verify_csrf(request: Request, form_token: str = "") -> None:
    """Validate double-submit CSRF token on state-changing requests."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_token = request.headers.get("x-csrf-token", "") or form_token
    if not cookie_token or not header_token or not constant_time_eq(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF security token. Please refresh and try again.",
        )


def create_user_session(
    db: Session,
    settings: Settings,
    user: User,
    request: Request,
    response: Response,
) -> UserSession:
    raw_token = generate_token(32)
    expires_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(
        hours=settings.session_ttl_hours
    )
    sess = UserSession(
        user_id=user.id,
        token_hash=sha256_hex(raw_token),
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent", "")[:380],
        expires_at=expires_at,
    )
    db.add(sess)
    db.flush()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return sess


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def resolve_authenticated_user(request: Request) -> Optional[tuple[User, UserSession]]:
    """Server-side session verification. Never trusts any frontend-supplied user_id."""
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(settings.session_cookie_name, "")
    if not raw_token or len(raw_token) < 20:
        return None
    token_hash = sha256_hex(raw_token)
    now = datetime.datetime.now(datetime.timezone.utc)
    with system_session(request.app.state.session_factory) as db:
        sess = db.execute(
            select(UserSession).where(UserSession.token_hash == token_hash)
        ).scalar_one_or_none()
        if not sess or sess.revoked_at is not None:
            return None
        exp = sess.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=datetime.timezone.utc)
        if exp <= now:
            return None
        user = db.execute(select(User).where(User.id == sess.user_id)).scalar_one_or_none()
        if not user or not user.is_active:
            return None
        db.expunge(user)
        db.expunge(sess)
        return user, sess


def require_user(request: Request) -> tuple[User, UserSession]:
    pair = resolve_authenticated_user(request)
    if not pair:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    return pair


def log_audit(
    request: Request,
    action: str,
    user_id: Optional[str] = None,
    resource: str = "",
    details: str = "",
) -> None:
    try:
        with system_session(request.app.state.session_factory) as db:
            db.add(
                AuditLog(
                    user_id=user_id,
                    action=action[:80],
                    resource=resource[:120],
                    ip_address=client_ip(request),
                    details=details[:1000],
                )
            )
    except Exception:
        pass
