"""Authentication & Google Web OAuth routes (Sign Up, Login, Google Sign-In, Verify, Reset, Gmail Connect)."""

from __future__ import annotations

import datetime
from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import select

from saas.config import Settings
from saas.crypto import (
    SecretBox,
    SignedTokenCodec,
    generate_token,
    hash_password,
    needs_rehash,
    sha256_hex,
    verify_password,
)
from saas.db import system_session, tenant_session
from saas.email_utils import validate_email_addr
from saas.mailer import send_password_reset_email, send_verification_email, send_welcome_email
from saas.models import (
    EmailVerificationToken,
    GmailConnection,
    PasswordResetToken,
    Subscription,
    User,
    UserProfile,
    UserSession,
    UserSetting,
)
from saas.oauth import (
    OAuthError,
    build_gmail_connect_url,
    build_login_auth_url,
    exchange_code_for_tokens,
    fetch_google_userinfo,
    revoke_google_token,
)
from saas.security import (
    clear_session_cookie,
    create_user_session,
    enforce_rate_limit,
    ensure_csrf_cookie,
    log_audit,
    require_user,
    resolve_authenticated_user,
    verify_csrf,
)

router = APIRouter()


def _provision_new_user_records(db, user: User, full_name: str = "", avatar_url: str = "", plan: str = "free") -> None:
    db.add(UserProfile(user_id=user.id, full_name=full_name[:150], avatar_url=avatar_url[:580]))
    db.add(Subscription(user_id=user.id, plan_code=plan, status="active"))
    db.add(
        UserSetting(
            user_id=user.id,
            default_subject=f"Application for Software Engineering Internship – {full_name or 'Candidate'}",
            daily_send_limit=20 if plan == "free" else 250,
        )
    )
    db.flush()


def _create_verification_token(db, user_id: str, purpose: str, hours: int) -> str:
    raw = generate_token(32)
    expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=hours)
    if purpose == "verify_email":
        db.add(EmailVerificationToken(user_id=user_id, token_hash=sha256_hex(raw), expires_at=expires))
    else:
        db.add(PasswordResetToken(user_id=user_id, token_hash=sha256_hex(raw), expires_at=expires))
    db.flush()
    return raw


@router.get("/", response_class=HTMLResponse)
def landing_page(request: Request):
    if resolve_authenticated_user(request):
        return RedirectResponse(url="/dashboard", status_code=302)
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="landing.html",
        context={
            "app_name": settings.app_name,
            "google_oauth_enabled": settings.google_oauth_configured,
        },
    )
    ensure_csrf_cookie(request, resp, settings)
    return resp


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request, error: str = "", msg: str = ""):
    if resolve_authenticated_user(request):
        return RedirectResponse(url="/dashboard", status_code=302)
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_signup.html",
        context={"app_name": settings.app_name, "error": error, "msg": msg, "google_oauth_enabled": settings.google_oauth_configured},
    )
    csrf = ensure_csrf_cookie(request, resp, settings)
    return resp


@router.post("/signup")
def signup_submit(
    request: Request,
    full_name: str = Form(""),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str = Form(""),
):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "signup", 12, 300)
    verify_csrf(request, form_token=csrf_token)

    ok, norm_email, err = validate_email_addr(email)
    if not ok:
        return RedirectResponse(url=f"/signup?error={err}", status_code=303)
    if len(password) < 8:
        return RedirectResponse(url="/signup?error=Password+must+be+at+least+8+characters.", status_code=303)
    if password != confirm_password:
        return RedirectResponse(url="/signup?error=Passwords+do+not+match.", status_code=303)
    clean_name = (full_name or "").strip()[:150]
    if not clean_name:
        return RedirectResponse(url="/signup?error=Full+name+is+required.", status_code=303)

    verify_raw = ""
    with system_session(request.app.state.session_factory) as db:
        existing = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
        if existing:
            return RedirectResponse(url="/signup?error=An+account+with+this+email+already+exists.", status_code=303)
        is_owner = bool(settings.owner_email and norm_email == settings.owner_email)
        user = User(
            email=norm_email,
            password_hash=hash_password(password),
            role="owner" if is_owner else "user",
            plan="owner" if is_owner else "free",
            is_verified=False,
            is_active=True,
        )
        db.add(user)
        db.flush()
        _provision_new_user_records(db, user, full_name=clean_name, plan="owner" if is_owner else "free")
        verify_raw = _create_verification_token(db, user.id, "verify_email", hours=24)
        user_id = user.id

    verify_url = f"{settings.app_base_url}/verify-email?token={verify_raw}"
    sent_ok, sent_info = send_verification_email(settings, norm_email, clean_name, verify_url)
    log_audit(request, "user.signup", user_id=user_id, resource="users", details=f"smtp={sent_info}")

    if sent_ok:
        return RedirectResponse(
            url="/login?msg=Account+created!+Please+verify+your+email+using+the+link+we+sent+before+logging+in.",
            status_code=303,
        )
    # Dev/unconfigured SMTP graceful notice (never crashes, does NOT leak tokens in prod!)
    if not settings.is_prod:
        return RedirectResponse(
            url=f"/login?msg=Account+created.+SMTP+not+configured+in+dev.+Verify+manually:+/verify-email%3Ftoken%3D{verify_raw}",
            status_code=303,
        )
    return RedirectResponse(
        url="/login?msg=Account+created.+Contact+admin+or+configure+SMTP_USER/SMTP_APP_PASSWORD+to+receive+verification+emails.",
        status_code=303,
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = "", msg: str = ""):
    if resolve_authenticated_user(request):
        return RedirectResponse(url="/dashboard", status_code=302)
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_login.html",
        context={"app_name": settings.app_name, "error": error, "msg": msg, "google_oauth_enabled": settings.google_oauth_configured},
    )
    ensure_csrf_cookie(request, resp, settings)
    return resp


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(""),
):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "login", 20, 300)
    verify_csrf(request, form_token=csrf_token)

    ok, norm_email, _ = validate_email_addr(email)
    if not ok:
        return RedirectResponse(url="/login?error=Invalid+email+or+password.", status_code=303)

    with system_session(request.app.state.session_factory) as db:
        user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
        if not user or not user.is_active or not verify_password(password, user.password_hash):
            log_audit(request, "user.login_failed", resource="auth", details=norm_email)
            return RedirectResponse(url="/login?error=Invalid+email+or+password.", status_code=303)
        if not user.is_verified:
            return RedirectResponse(
                url="/login?error=Please+verify+your+email+address+before+signing+in.+Need+a+new+link%3F+Use+Resend+Verification.",
                status_code=303,
            )
        if user.password_hash and needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = datetime.datetime.now(datetime.timezone.utc)
        resp = RedirectResponse(url="/dashboard", status_code=303)
        create_user_session(db, settings, user, request, resp)
        user_id = user.id

    log_audit(request, "user.login", user_id=user_id, resource="auth", details="password")
    return resp


@router.get("/verify-email", response_class=HTMLResponse)
def verify_email(request: Request, token: str = Query("")):
    settings: Settings = request.app.state.settings
    if not token:
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="auth_verify_result.html",
            context={"app_name": settings.app_name, "success": False, "title": "Invalid Link", "message": "Missing email verification token."},
            status_code=400,
        )
    now = datetime.datetime.now(datetime.timezone.utc)
    thash = sha256_hex(token)
    user_email = ""
    user_name = ""
    with system_session(request.app.state.session_factory) as db:
        rec = db.execute(
            select(EmailVerificationToken).where(EmailVerificationToken.token_hash == thash)
        ).scalar_one_or_none()
        if not rec or rec.used_at is not None:
            return request.app.state.templates.TemplateResponse(
                request=request,
                name="auth_verify_result.html",
                context={"app_name": settings.app_name, "success": False, "title": "Link Already Used or Invalid", "message": "This verification link is invalid or has already been used. You can request a fresh link below."},
                status_code=400,
            )
        exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=datetime.timezone.utc)
        if exp <= now:
            return request.app.state.templates.TemplateResponse(
                request=request,
                name="auth_verify_result.html",
                context={"app_name": settings.app_name, "success": False, "title": "Verification Link Expired", "message": "This verification link has expired. Request a new verification email to continue."},
                status_code=400,
            )
        user = db.execute(select(User).where(User.id == rec.user_id)).scalar_one_or_none()
        if not user:
            return request.app.state.templates.TemplateResponse(
                request=request,
                name="auth_verify_result.html",
                context={"app_name": settings.app_name, "success": False, "title": "Account Not Found", "message": "We could not find an account matching this link."},
                status_code=404,
            )
        prof = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        user.is_verified = True
        rec.used_at = now
        uid = user.id
        user_email = user.email
        user_name = prof.full_name if prof else ""
    send_welcome_email(settings, user_email, user_name)
    log_audit(request, "user.email_verified", user_id=uid, resource="users")
    return request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_verify_result.html",
        context={"app_name": settings.app_name, "success": True, "title": "Email Verified!", "message": "Your account is verified and ready. A welcome email has been sent — you can now sign in."},
    )


@router.get("/resend-verification", response_class=HTMLResponse)
def resend_verification_page(request: Request, error: str = "", msg: str = ""):
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_resend.html",
        context={"app_name": settings.app_name, "error": error, "msg": msg},
    )
    ensure_csrf_cookie(request, resp, settings)
    return resp


@router.post("/resend-verification")
def resend_verification_submit(request: Request, email: str = Form(...), csrf_token: str = Form("")):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "resend_verify", 5, 300)
    verify_csrf(request, form_token=csrf_token)

    ok, norm_email, _ = validate_email_addr(email)
    verify_raw = ""
    full_name = ""
    if ok:
        with system_session(request.app.state.session_factory) as db:
            user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
            if user and user.is_active and not user.is_verified:
                prof = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
                full_name = prof.full_name if prof else ""
                verify_raw = _create_verification_token(db, user.id, "verify_email", hours=24)
                log_audit(request, "user.verify_resent", user_id=user.id, resource="auth")
        if verify_raw:
            verify_url = f"{settings.app_base_url}/verify-email?token={verify_raw}"
            send_verification_email(settings, norm_email, full_name, verify_url)

    # Generic response prevents email enumeration
    return RedirectResponse(
        url="/resend-verification?msg=If+an+unverified+account+exists+for+that+email,+a+new+verification+link+has+been+sent.",
        status_code=303,
    )


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request, error: str = "", msg: str = ""):
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_forgot.html",
        context={"app_name": settings.app_name, "error": error, "msg": msg},
    )
    ensure_csrf_cookie(request, resp, settings)
    return resp


@router.post("/forgot-password")
def forgot_password_submit(request: Request, email: str = Form(...), csrf_token: str = Form("")):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "forgot", 8, 300)
    verify_csrf(request, form_token=csrf_token)

    ok, norm_email, _ = validate_email_addr(email)
    reset_raw = ""
    if ok:
        with system_session(request.app.state.session_factory) as db:
            user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
            if user and user.is_active:
                reset_raw = _create_verification_token(db, user.id, "reset_password", hours=1)
                uid = user.id
                log_audit(request, "user.password_reset_requested", user_id=uid, resource="auth")
        if reset_raw:
            reset_url = f"{settings.app_base_url}/reset-password?token={reset_raw}"
            send_password_reset_email(settings, norm_email, reset_url)

    # Always return generic message to prevent email enumeration
    return RedirectResponse(
        url="/forgot-password?msg=If+an+account+exists+for+that+email,+a+password+reset+link+has+been+sent.",
        status_code=303,
    )


@router.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(request: Request, token: str = Query(""), error: str = ""):
    settings: Settings = request.app.state.settings
    resp = request.app.state.templates.TemplateResponse(
        request=request,
        name="auth_reset.html",
        context={"app_name": settings.app_name, "token": token, "error": error},
    )
    ensure_csrf_cookie(request, resp, settings)
    return resp


@router.post("/reset-password")
def reset_password_submit(
    request: Request,
    token: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str = Form(""),
):
    enforce_rate_limit(request, "reset", 10, 300)
    verify_csrf(request, form_token=csrf_token)

    if len(password) < 8:
        return RedirectResponse(url=f"/reset-password?token={token}&error=Password+must+be+at+least+8+characters.", status_code=303)
    if password != confirm_password:
        return RedirectResponse(url=f"/reset-password?token={token}&error=Passwords+do+not+match.", status_code=303)

    now = datetime.datetime.now(datetime.timezone.utc)
    thash = sha256_hex(token)
    with system_session(request.app.state.session_factory) as db:
        rec = db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == thash)
        ).scalar_one_or_none()
        if not rec or rec.used_at is not None:
            return RedirectResponse(url="/login?error=Invalid+or+expired+reset+link.", status_code=303)
        exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=datetime.timezone.utc)
        if exp <= now:
            return RedirectResponse(url="/login?error=Reset+link+has+expired.", status_code=303)
        user = db.execute(select(User).where(User.id == rec.user_id)).scalar_one_or_none()
        if not user:
            return RedirectResponse(url="/login?error=Account+not+found.", status_code=303)
        user.password_hash = hash_password(password)
        user.is_verified = True
        rec.used_at = now
        # Revoke all existing sessions on password reset for security
        sessions = db.execute(
            select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        ).scalars().all()
        for s in sessions:
            s.revoked_at = now
        uid = user.id

    log_audit(request, "user.password_reset_complete", user_id=uid, resource="auth")
    return RedirectResponse(url="/login?msg=Password+updated!+Please+sign+in+with+your+new+password.", status_code=303)


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form("")):
    settings: Settings = request.app.state.settings
    pair = resolve_authenticated_user(request)
    if pair:
        user, sess = pair
        with system_session(request.app.state.session_factory) as db:
            db_sess = db.execute(select(UserSession).where(UserSession.id == sess.id)).scalar_one_or_none()
            if db_sess:
                db_sess.revoked_at = datetime.datetime.now(datetime.timezone.utc)
        log_audit(request, "user.logout", user_id=user.id, resource="auth")
    resp = RedirectResponse(url="/login?msg=Signed+out+safely.", status_code=303)
    clear_session_cookie(resp, settings)
    return resp


# -------------------- GOOGLE SIGN-IN (WEB OAUTH 2.0) --------------------
@router.get("/auth/google/login")
def google_login_start(request: Request):
    settings: Settings = request.app.state.settings
    codec: SignedTokenCodec = request.app.state.token_codec
    if not settings.google_oauth_configured:
        return RedirectResponse(
            url="/login?error=Google+Sign-In+is+not+configured+yet+(set+GOOGLE_CLIENT_ID+and+GOOGLE_CLIENT_SECRET).",
            status_code=303,
        )
    nonce = generate_token(16)
    state = codec.sign({"purpose": "login", "nonce": nonce})
    url = build_login_auth_url(settings, state)
    resp = RedirectResponse(url=url, status_code=302)
    resp.set_cookie("hc_oauth_nonce", nonce, httponly=True, secure=settings.cookie_secure, samesite="lax", max_age=600, path="/")
    return resp


@router.get("/auth/google/callback")
def google_login_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    settings: Settings = request.app.state.settings
    codec: SignedTokenCodec = request.app.state.token_codec
    if error:
        return RedirectResponse(url=f"/login?error=Google+sign-in+cancelled:+{error}", status_code=303)
    payload = codec.verify(state, max_age_seconds=600)
    cookie_nonce = request.cookies.get("hc_oauth_nonce", "")
    if not payload or payload.get("purpose") != "login" or not cookie_nonce or payload.get("nonce") != cookie_nonce:
        return RedirectResponse(url="/login?error=Invalid+OAuth+state.+Please+try+again.", status_code=303)

    try:
        tokens = exchange_code_for_tokens(settings, code, settings.google_login_redirect_uri)
        info = fetch_google_userinfo(tokens["access_token"])
    except OAuthError as exc:
        return RedirectResponse(url=f"/login?error={str(exc)}", status_code=303)

    google_sub = str(info.get("sub", "")).strip()
    email = str(info.get("email", "")).strip().lower()
    email_verified = bool(info.get("email_verified", False))
    full_name = str(info.get("name", "")).strip()
    picture = str(info.get("picture", "")).strip()
    if not google_sub or not email or not email_verified:
        return RedirectResponse(url="/login?error=Google+account+email+must+be+verified.", status_code=303)

    with system_session(request.app.state.session_factory) as db:
        user = db.execute(select(User).where(User.google_sub == google_sub)).scalar_one_or_none()
        if not user:
            user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if user:
                user.google_sub = google_sub
                user.is_verified = True
            else:
                plan = "owner" if (settings.owner_email and email == settings.owner_email) else "free"
                role = "owner" if plan == "owner" else "user"
                user = User(email=email, google_sub=google_sub, role=role, plan=plan, is_verified=True, is_active=True)
                db.add(user)
                db.flush()
                _provision_new_user_records(db, user, full_name=full_name, avatar_url=picture, plan=plan)
        if not user.is_active:
            return RedirectResponse(url="/login?error=Account+is+disabled.", status_code=303)
        user.last_login_at = datetime.datetime.now(datetime.timezone.utc)
        resp = RedirectResponse(url="/dashboard", status_code=303)
        create_user_session(db, settings, user, request, resp)
        resp.delete_cookie("hc_oauth_nonce", path="/")
        uid = user.id

    log_audit(request, "user.login_google", user_id=uid, resource="auth")
    return resp


# -------------------- PER-USER CONNECT GMAIL (WEB OAUTH 2.0) --------------------
@router.get("/integrations/gmail/connect")
def gmail_connect_start(request: Request, email: str = Query("")):
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login", status_code=302)
    user, _ = pair
    settings: Settings = request.app.state.settings
    codec: SignedTokenCodec = request.app.state.token_codec
    if not settings.google_oauth_configured:
        return RedirectResponse(
            url="/gmail?error=Google+Web+OAuth+is+not+configured+on+this+server+yet.",
            status_code=303,
        )
    ok_hint, norm_hint, _ = validate_email_addr(email)
    nonce = generate_token(16)
    state = codec.sign({"purpose": "gmail_connect", "user_id": user.id, "nonce": nonce})
    url = build_gmail_connect_url(settings, state, login_hint=norm_hint if ok_hint else "")
    resp = RedirectResponse(url=url, status_code=302)
    resp.set_cookie("hc_gmail_nonce", nonce, httponly=True, secure=settings.cookie_secure, samesite="lax", max_age=600, path="/")
    return resp


@router.get("/integrations/gmail/callback")
def gmail_connect_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login?error=Please+log+in+before+connecting+Gmail.", status_code=303)
    user, _ = pair
    settings: Settings = request.app.state.settings
    codec: SignedTokenCodec = request.app.state.token_codec
    box: SecretBox = request.app.state.secret_box

    if error:
        return RedirectResponse(url=f"/gmail?error=Gmail+authorization+cancelled:+{error}", status_code=303)
    payload = codec.verify(state, max_age_seconds=600)
    cookie_nonce = request.cookies.get("hc_gmail_nonce", "")
    if (
        not payload
        or payload.get("purpose") != "gmail_connect"
        or payload.get("user_id") != user.id
        or not cookie_nonce
        or payload.get("nonce") != cookie_nonce
    ):
        return RedirectResponse(url="/gmail?error=Invalid+or+mismatched+OAuth+state.", status_code=303)

    try:
        tokens = exchange_code_for_tokens(settings, code, settings.google_gmail_redirect_uri)
        info = fetch_google_userinfo(tokens["access_token"])
    except OAuthError as exc:
        return RedirectResponse(url=f"/gmail?error={str(exc)}", status_code=303)

    granted_scopes = str(tokens.get("scope", "") or "")
    if "https://www.googleapis.com/auth/gmail.send" not in granted_scopes:
        return RedirectResponse(
            url="/gmail?error=Permission+missing:+Google+did+NOT+grant+'Send+email+on+your+behalf'.+Click+Connect+Gmail+again+and+CHECK+the+permission+checkbox+on+Google's+screen.",
            status_code=303,
        )

    gmail_email = str(info.get("email", "")).strip().lower()
    if not gmail_email:
        return RedirectResponse(url="/gmail?error=Could+not+identify+Gmail+address.", status_code=303)

    expires_in = int(tokens.get("expires_in", 3500) or 3500)
    expiry = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=expires_in)

    with tenant_session(request.app.state.session_factory, user.id) as db:
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id)).scalar_one_or_none()
        enc_access = box.encrypt_str(tokens["access_token"])
        enc_refresh = box.encrypt_str(tokens["refresh_token"]) if tokens.get("refresh_token") else ""
        if conn:
            conn.gmail_email = gmail_email
            conn.encrypted_access_token = enc_access
            if enc_refresh:
                conn.encrypted_refresh_token = enc_refresh
            conn.scopes = tokens.get("scope", "")
            conn.token_expiry = expiry
            conn.is_active = True
            conn.updated_at = datetime.datetime.now(datetime.timezone.utc)
        else:
            db.add(
                GmailConnection(
                    user_id=user.id,
                    gmail_email=gmail_email,
                    encrypted_access_token=enc_access,
                    encrypted_refresh_token=enc_refresh,
                    scopes=tokens.get("scope", ""),
                    token_expiry=expiry,
                    is_active=True,
                )
            )

    log_audit(request, "gmail.connected", user_id=user.id, resource="gmail_connections", details=f"{gmail_email} scopes={granted_scopes}")
    missing_tips = []
    if "https://www.googleapis.com/auth/gmail.readonly" not in granted_scopes:
        missing_tips.append("Read your email (for HR Reply Tracking)")
    if "https://www.googleapis.com/auth/gmail.compose" not in granted_scopes:
        missing_tips.append("Manage drafts (for Follow-up Drafts)")
    if missing_tips:
        tip = " + ".join(missing_tips)
        resp = RedirectResponse(
            url=f"/gmail?msg=Gmail+connected+for+sending!+(Tip:+To+unlock+{tip.replace(' ', '+')},+click+Reconnect+Gmail+and+check+those+boxes.)",
            status_code=303,
        )
    else:
        resp = RedirectResponse(url="/gmail?msg=Gmail+connected+for+sending,+HR+Reply+Tracking,+and+Follow-up+Drafts!", status_code=303)
    resp.delete_cookie("hc_gmail_nonce", path="/")
    return resp


@router.post("/api/gmail/disconnect")
def gmail_disconnect(request: Request):
    user, _ = require_user(request)
    verify_csrf(request)
    box: SecretBox = request.app.state.secret_box
    token_to_revoke = ""
    with tenant_session(request.app.state.session_factory, user.id) as db:
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id)).scalar_one_or_none()
        if conn:
            try:
                token_to_revoke = box.decrypt_str(conn.encrypted_refresh_token or conn.encrypted_access_token)
            except ValueError:
                token_to_revoke = ""
            db.delete(conn)
    if token_to_revoke:
        revoke_google_token(token_to_revoke)
    log_audit(request, "gmail.disconnected", user_id=user.id, resource="gmail_connections")
    return JSONResponse({"ok": True})
