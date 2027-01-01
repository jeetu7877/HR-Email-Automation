"""Minimal additive JSON endpoints strictly for the React + TypeScript SPA.

Reuses all existing models, crypto, mailer, RLS sessions, and security helpers.
Does NOT alter or remove any existing Jinja SSR or /api/* route.
"""

from __future__ import annotations

import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from saas.config import Settings
from saas.crypto import hash_password, needs_rehash, sha256_hex, verify_password
from saas.db import system_session, tenant_session
from saas.email_utils import validate_email_addr
from saas.mailer import send_password_reset_email, send_verification_email, send_welcome_email
from saas.models import (
    EmailCampaign,
    EmailSendHistory,
    EmailTemplate,
    EmailVerificationToken,
    FollowUpDraft,
    GmailConnection,
    HRContact,
    HRReply,
    PasswordResetToken,
    ResumeFile,
    Subscription,
    User,
    UserProfile,
    UserSession,
    UserSetting,
)
from saas.plans import get_plan
from saas.routes.api import _get_user_plan_and_usage
from saas.routes.auth import _create_verification_token, _provision_new_user_records
from saas.security import (
    clear_session_cookie,
    create_user_session,
    enforce_rate_limit,
    ensure_csrf_cookie,
    log_audit,
    require_user,
    verify_csrf,
)

router = APIRouter(prefix="/api/spa", tags=["spa"])


def _utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=datetime.timezone.utc) if dt.tzinfo is None else dt.astimezone(datetime.timezone.utc)


def _serialize_me(db, user: User, settings: Settings, current_session_id: str) -> dict:
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
    gmail = db.execute(
        select(GmailConnection).where(GmailConnection.user_id == user.id, GmailConnection.is_active.is_(True))
    ).scalar_one_or_none()
    uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
    plan, usage = _get_user_plan_and_usage(db, user, settings)
    unread_replies = db.execute(
        select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.is_read.is_(False))
    ).scalar() or 0
    pending_approvals = db.execute(
        select(func.count(HRContact.id)).where(
            HRContact.user_id == user.id,
            HRContact.approved.is_(False),
            HRContact.status.notin_(["Sent", "HR Replied"]),
        )
    ).scalar() or 0
    followup_draft_count = db.execute(
        select(func.count(FollowUpDraft.id)).where(
            FollowUpDraft.user_id == user.id,
            FollowUpDraft.status == "draft_created",
        )
    ).scalar() or 0
    failed_count = db.execute(
        select(func.count(EmailSendHistory.id)).where(
            EmailSendHistory.user_id == user.id,
            EmailSendHistory.send_mode == "live",
            EmailSendHistory.status == "Failed",
        )
    ).scalar() or 0
    scopes = (gmail.scopes if gmail else "") or ""
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "is_verified": user.is_verified,
            "plan": plan.code,
        },
        "profile": {
            "full_name": profile.full_name if profile else "",
            "phone": profile.phone if profile else "",
            "institution": profile.institution if profile else "",
            "degree": profile.degree if profile else "",
            "branch": profile.branch if profile else "",
            "graduation_year": profile.graduation_year if profile else "",
            "cgpa": profile.cgpa if profile else "",
            "skills": profile.skills if profile else "",
            "projects": profile.projects if profile else "",
            "linkedin_url": profile.linkedin_url if profile else "",
            "github_url": profile.github_url if profile else "",
            "leetcode_url": profile.leetcode_url if profile else "",
            "signature": profile.signature if profile else "",
            "avatar_url": profile.avatar_url if profile else "",
        },
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "max_contacts": plan.max_contacts,
            "daily_email_limit": plan.daily_email_limit,
            "max_resumes": plan.max_resumes,
            "max_templates": plan.max_templates,
            "price_label": plan.price_label,
        },
        "usage": usage,
        "settings": {
            "default_subject": uset.default_subject if uset else "",
            "daily_send_limit": uset.daily_send_limit if uset else 20,
            "batch_send_limit": uset.batch_send_limit if uset else 10,
            "send_delay_seconds": uset.send_delay_seconds if uset else 6,
            "max_send_retries": uset.max_send_retries if uset else 2,
            "notify_on_batch_complete": bool(uset.notify_on_batch_complete) if uset else True,
            "notify_on_failure": bool(uset.notify_on_failure) if uset else True,
            "followup_enabled": bool(uset.followup_enabled) if uset else True,
            "followup_delay_days": int(uset.followup_delay_days) if uset else settings.followup_default_delay_days,
        },
        "gmail": {
            "connected": bool(gmail),
            "email": gmail.gmail_email if gmail else "",
            "connected_at": gmail.connected_at.isoformat() if (gmail and gmail.connected_at) else None,
            "has_send_scope": "https://www.googleapis.com/auth/gmail.send" in scopes,
            "has_compose_scope": "https://www.googleapis.com/auth/gmail.compose" in scopes,
            "has_readonly_scope": "https://www.googleapis.com/auth/gmail.readonly" in scopes,
            "sync_enabled": bool(gmail and gmail.sync_enabled),
            "last_synced_at": gmail.last_synced_at.isoformat() if (gmail and gmail.last_synced_at) else None,
            "last_sync_error": (gmail.last_sync_error if gmail else "") or "",
        },
        "badges": {
            "unread_replies": unread_replies,
            "pending_approvals": pending_approvals,
            "followup_drafts": followup_draft_count,
            "failed_sends": failed_count,
        },
        "features": {
            "google_oauth_enabled": settings.google_oauth_configured,
            "ai_enabled": bool(settings.gemini_api_key),
            "sync_interval_minutes": max(1, settings.sync_interval_seconds // 60),
        },
        "current_session_id": current_session_id,
    }


@router.get("/csrf")
def spa_csrf(request: Request, response: Response):
    token = ensure_csrf_cookie(request, response, request.app.state.settings)
    return {"csrf_token": token}


@router.get("/me")
def spa_me(request: Request, response: Response):
    user, sess = require_user(request)
    ensure_csrf_cookie(request, response, request.app.state.settings)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        return _serialize_me(db, user, request.app.state.settings, sess.id)


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def spa_login(request: Request, payload: LoginIn):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "login", 15, 300)
    verify_csrf(request)
    ok, norm_email, _ = validate_email_addr(payload.email)
    if not ok or not payload.password:
        raise HTTPException(status_code=400, detail="Please enter a valid email and password.")

    with system_session(request.app.state.session_factory) as db:
        user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
        if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if not user.is_active:
            raise HTTPException(status_code=403, detail="This account has been disabled.")
        if not user.is_verified:
            raise HTTPException(status_code=403, detail="Please verify your email address before signing in.")
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(payload.password)
        user.last_login_at = datetime.datetime.now(datetime.timezone.utc)
        resp = JSONResponse({"ok": True})
        sess = create_user_session(db, settings, user, request, resp)
        ensure_csrf_cookie(request, resp, settings)
        uid = user.id
        sess_id = sess.id
    log_audit(request, "user.login_spa", user_id=uid, resource="auth")
    with tenant_session(request.app.state.session_factory, uid) as db:
        u = db.execute(select(User).where(User.id == uid)).scalar_one()
        import json
        resp.body = json.dumps({"ok": True, "session": _serialize_me(db, u, settings, sess_id)}).encode("utf-8")
        resp.headers["content-length"] = str(len(resp.body))
    return resp


class SignupIn(BaseModel):
    full_name: str
    email: str
    password: str
    confirm_password: str


@router.post("/auth/signup", status_code=201)
def spa_signup(request: Request, payload: SignupIn):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "signup", 12, 300)
    verify_csrf(request)
    ok, norm_email, err = validate_email_addr(payload.email)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    clean_name = (payload.full_name or "").strip()[:150]
    if not clean_name:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    with system_session(request.app.state.session_factory) as db:
        if db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        is_owner = bool(settings.owner_email and norm_email == settings.owner_email)
        user = User(
            email=norm_email,
            password_hash=hash_password(payload.password),
            role="owner" if is_owner else "user",
            plan="owner" if is_owner else "free",
            is_verified=False,
            is_active=True,
        )
        db.add(user)
        db.flush()
        _provision_new_user_records(db, user, full_name=clean_name, plan="owner" if is_owner else "free")
        verify_raw = _create_verification_token(db, user.id, "verify_email", hours=24)
        uid = user.id

    verify_url = f"{settings.app_base_url}/verify-email?token={verify_raw}"
    sent_ok, sent_info = send_verification_email(settings, norm_email, clean_name, verify_url)
    log_audit(request, "user.signup_spa", user_id=uid, resource="users", details=f"smtp={sent_info}")
    return {
        "ok": True,
        "email_sent": sent_ok,
        "message": (
            "Account created! Check your inbox for the verification link before signing in."
            if sent_ok
            else "Account created, but email delivery is not configured yet. Please contact the administrator."
        ),
    }


@router.post("/auth/logout")
def spa_logout(request: Request, response: Response):
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(settings.session_cookie_name, "")
    if raw_token:
        th = sha256_hex(raw_token)
        with system_session(request.app.state.session_factory) as db:
            sess = db.execute(select(UserSession).where(UserSession.token_hash == th)).scalar_one_or_none()
            if sess and not sess.revoked_at:
                sess.revoked_at = datetime.datetime.now(datetime.timezone.utc)
    clear_session_cookie(response, settings)
    return {"ok": True}


class TokenIn(BaseModel):
    token: str


@router.post("/auth/verify-email")
def spa_verify_email(request: Request, payload: TokenIn):
    settings: Settings = request.app.state.settings
    raw = (payload.token or "").strip()
    if len(raw) < 16:
        raise HTTPException(status_code=400, detail="Invalid verification link.")
    now = datetime.datetime.now(datetime.timezone.utc)
    th = sha256_hex(raw)
    welcome_email = ""
    welcome_name = ""
    with system_session(request.app.state.session_factory) as db:
        tok = db.execute(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == th)).scalar_one_or_none()
        if not tok or tok.used_at is not None or (_utc(tok.expires_at) or now) <= now:
            raise HTTPException(status_code=400, detail="Verification link is invalid, expired, or already used.")
        user = db.execute(select(User).where(User.id == tok.user_id)).scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Account not found.")
        tok.used_at = now
        user.is_verified = True
        prof = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        welcome_email = user.email
        welcome_name = prof.full_name if prof else ""
    send_welcome_email(settings, welcome_email, welcome_name)
    return {"ok": True, "message": "Email verified successfully! You can now sign in."}


class EmailOnlyIn(BaseModel):
    email: str


@router.post("/auth/resend-verification")
def spa_resend_verification(request: Request, payload: EmailOnlyIn):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "resend_verify", 5, 300)
    verify_csrf(request)
    ok, norm_email, _ = validate_email_addr(payload.email)
    verify_raw = ""
    full_name = ""
    if ok:
        with system_session(request.app.state.session_factory) as db:
            user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
            if user and user.is_active and not user.is_verified:
                prof = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
                full_name = prof.full_name if prof else ""
                verify_raw = _create_verification_token(db, user.id, "verify_email", hours=24)
        if verify_raw:
            send_verification_email(settings, norm_email, full_name, f"{settings.app_base_url}/verify-email?token={verify_raw}")
    return {"ok": True, "message": "If an unverified account exists for that email, a new verification link has been sent."}


@router.post("/auth/forgot-password")
def spa_forgot_password(request: Request, payload: EmailOnlyIn):
    settings: Settings = request.app.state.settings
    enforce_rate_limit(request, "forgot", 8, 300)
    verify_csrf(request)
    ok, norm_email, _ = validate_email_addr(payload.email)
    reset_raw = ""
    if ok:
        with system_session(request.app.state.session_factory) as db:
            user = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
            if user and user.is_active:
                reset_raw = _create_verification_token(db, user.id, "reset_password", hours=1)
        if reset_raw:
            send_password_reset_email(settings, norm_email, f"{settings.app_base_url}/reset-password?token={reset_raw}")
    return {"ok": True, "message": "If an account exists for that email, a password reset link has been sent."}


class ResetPwIn(BaseModel):
    token: str
    new_password: str


@router.post("/auth/reset-password")
def spa_reset_password(request: Request, payload: ResetPwIn):
    enforce_rate_limit(request, "reset_pw", 10, 300)
    verify_csrf(request)
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    now = datetime.datetime.now(datetime.timezone.utc)
    th = sha256_hex((payload.token or "").strip())
    with system_session(request.app.state.session_factory) as db:
        tok = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == th)).scalar_one_or_none()
        if not tok or tok.used_at is not None or (_utc(tok.expires_at) or now) <= now:
            raise HTTPException(status_code=400, detail="Reset link is invalid, expired, or already used.")
        user = db.execute(select(User).where(User.id == tok.user_id)).scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Account not found.")
        tok.used_at = now
        user.password_hash = hash_password(payload.new_password)
        for s in db.execute(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))).scalars().all():
            s.revoked_at = now
    return {"ok": True, "message": "Password reset successfully. Please sign in."}


@router.get("/account/sessions")
def spa_list_sessions(request: Request):
    user, sess = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        rows = db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .order_by(UserSession.created_at.desc())
        ).scalars().all()
        return {
            "sessions": [
                {
                    "id": r.id,
                    "ip_address": r.ip_address,
                    "user_agent": r.user_agent,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                    "is_current": r.id == sess.id,
                }
                for r in rows
            ]
        }


@router.get("/dashboard")
def spa_dashboard(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        total_contacts = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id)).scalar() or 0
        sent = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Sent")).scalar() or 0
        failed = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Failed")).scalar() or 0
        pending = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id, HRContact.status.in_(["Pending", "Draft", "Approved"]))).scalar() or 0
        replies = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id)).scalar() or 0
        unread_replies = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.is_read.is_(False))).scalar() or 0
        interviews = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.category == "Interview Scheduled")).scalar() or 0
        followups_active = db.execute(select(func.count(FollowUpDraft.id)).where(FollowUpDraft.user_id == user.id, FollowUpDraft.status == "draft_created")).scalar() or 0
        recent_emails = db.execute(
            select(EmailSendHistory)
            .where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live")
            .order_by(EmailSendHistory.sent_at.desc())
            .limit(6)
        ).scalars().all()
        recent_replies = db.execute(
            select(HRReply).where(HRReply.user_id == user.id).order_by(HRReply.received_at.desc()).limit(5)
        ).scalars().all()
        pending_followups = db.execute(
            select(FollowUpDraft)
            .where(FollowUpDraft.user_id == user.id, FollowUpDraft.status == "draft_created")
            .order_by(FollowUpDraft.original_sent_at.asc())
            .limit(5)
        ).scalars().all()
        return {
            "stats": {
                "total_contacts": total_contacts,
                "sent": sent,
                "failed": failed,
                "pending": pending,
                "total_attempted": sent + failed,
                "success_rate": round((sent / (sent + failed)) * 100, 1) if (sent + failed) else 0.0,
                "replies": replies,
                "unread_replies": unread_replies,
                "interviews": interviews,
                "reply_rate": round((replies / sent) * 100, 1) if sent else 0.0,
                "followup_drafts": followups_active,
            },
            "recent_emails": [
                {
                    "id": h.id,
                    "company_name": h.company_name,
                    "recipient_email": h.recipient_email,
                    "subject": h.subject,
                    "status": h.status,
                    "sent_at": h.sent_at.isoformat() if h.sent_at else None,
                }
                for h in recent_emails
            ],
            "recent_replies": [
                {
                    "id": r.id,
                    "company_name": r.company_name,
                    "hr_email": r.hr_email,
                    "category": r.category,
                    "summary": r.summary,
                    "is_read": bool(r.is_read),
                    "received_at": r.received_at.isoformat() if r.received_at else None,
                }
                for r in recent_replies
            ],
            "pending_followups": [
                {
                    "id": f.id,
                    "company_name": f.company_name,
                    "hr_email": f.hr_email,
                    "subject": f.subject,
                    "original_sent_at": f.original_sent_at.isoformat() if f.original_sent_at else None,
                }
                for f in pending_followups
            ],
        }


# -------------------- TEMPLATES CRUD --------------------
class TemplateIn(BaseModel):
    name: str
    subject: str
    body: str
    is_default: bool = False


@router.get("/templates")
def list_templates(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        rows = db.execute(
            select(EmailTemplate).where(EmailTemplate.user_id == user.id).order_by(EmailTemplate.is_default.desc(), EmailTemplate.created_at.desc())
        ).scalars().all()
        return {
            "templates": [
                {
                    "id": t.id,
                    "name": t.name,
                    "subject": t.subject,
                    "body": t.body,
                    "is_default": bool(t.is_default),
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in rows
            ]
        }


@router.post("/templates", status_code=201)
def create_template(request: Request, payload: TemplateIn):
    user, _ = require_user(request)
    verify_csrf(request)
    if not payload.name.strip() or not payload.subject.strip() or not payload.body.strip():
        raise HTTPException(status_code=400, detail="Name, subject, and body are required.")
    with tenant_session(request.app.state.session_factory, user.id) as db:
        plan, _ = _get_user_plan_and_usage(db, user, request.app.state.settings)
        cnt = db.execute(select(func.count(EmailTemplate.id)).where(EmailTemplate.user_id == user.id)).scalar() or 0
        if cnt >= plan.max_templates:
            raise HTTPException(status_code=403, detail=f"{plan.name} plan allows up to {plan.max_templates} templates.")
        if payload.is_default:
            for old in db.execute(select(EmailTemplate).where(EmailTemplate.user_id == user.id, EmailTemplate.is_default.is_(True))).scalars().all():
                old.is_default = False
        t = EmailTemplate(
            user_id=user.id,
            name=payload.name.strip()[:160],
            subject=payload.subject.strip()[:300],
            body=payload.body.strip(),
            is_default=payload.is_default,
        )
        db.add(t)
        db.flush()
        return {"ok": True, "id": t.id}


@router.put("/templates/{template_id}")
def update_template(request: Request, template_id: str, payload: TemplateIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        t = db.execute(select(EmailTemplate).where(EmailTemplate.id == template_id, EmailTemplate.user_id == user.id)).scalar_one_or_none()
        if not t:
            raise HTTPException(status_code=404, detail="Template not found.")
        if payload.is_default:
            for old in db.execute(select(EmailTemplate).where(EmailTemplate.user_id == user.id, EmailTemplate.id != t.id, EmailTemplate.is_default.is_(True))).scalars().all():
                old.is_default = False
        t.name = payload.name.strip()[:160]
        t.subject = payload.subject.strip()[:300]
        t.body = payload.body.strip()
        t.is_default = payload.is_default
    return {"ok": True}


@router.delete("/templates/{template_id}")
def delete_template(request: Request, template_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        t = db.execute(select(EmailTemplate).where(EmailTemplate.id == template_id, EmailTemplate.user_id == user.id)).scalar_one_or_none()
        if not t:
            raise HTTPException(status_code=404, detail="Template not found.")
        db.delete(t)
    return {"ok": True}


@router.get("/campaigns")
def list_campaigns(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        rows = db.execute(
            select(EmailCampaign).where(EmailCampaign.user_id == user.id).order_by(EmailCampaign.created_at.desc()).limit(50)
        ).scalars().all()
        return {
            "campaigns": [
                {
                    "id": c.id,
                    "name": c.name,
                    "mode": c.mode,
                    "status": c.status,
                    "total_selected": c.total_selected,
                    "sent_count": c.sent_count,
                    "failed_count": c.failed_count,
                    "skipped_count": c.skipped_count,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "finished_at": c.finished_at.isoformat() if c.finished_at else None,
                }
                for c in rows
            ]
        }


@router.get("/analytics")
def spa_analytics(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        total_contacts = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id)).scalar() or 0
        sent = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Sent")).scalar() or 0
        failed = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Failed")).scalar() or 0
        followups = db.execute(select(func.count(FollowUpDraft.id)).where(FollowUpDraft.user_id == user.id, FollowUpDraft.status == "draft_created")).scalar() or 0
        replies = db.execute(select(HRReply).where(HRReply.user_id == user.id)).scalars().all()
        cat_counts: dict[str, int] = {}
        for r in replies:
            cat_counts[r.category] = cat_counts.get(r.category, 0) + 1
        hist = db.execute(select(EmailSendHistory).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live")).scalars().all()
        by_day: dict[str, dict[str, int]] = {}
        by_company: dict[str, dict[str, int]] = {}
        for h in hist:
            day = h.sent_at.strftime("%Y-%m-%d") if h.sent_at else "unknown"
            by_day.setdefault(day, {"sent": 0, "failed": 0})
            comp = h.company_name or "Unknown"
            by_company.setdefault(comp, {"sent": 0, "failed": 0, "replies": 0})
            if h.status == "Sent":
                by_day[day]["sent"] += 1
                by_company[comp]["sent"] += 1
            elif h.status == "Failed":
                by_day[day]["failed"] += 1
                by_company[comp]["failed"] += 1
        for r in replies:
            comp = r.company_name or "Unknown"
            by_company.setdefault(comp, {"sent": 0, "failed": 0, "replies": 0})
            by_company[comp]["replies"] += 1
        top_companies = sorted(by_company.items(), key=lambda kv: kv[1]["sent"], reverse=True)[:10]
        return {
            "totals": {
                "total_contacts": total_contacts,
                "sent": sent,
                "failed": failed,
                "replies": len(replies),
                "followups_created": followups,
                "success_rate": round(sent / (sent + failed) * 100, 1) if (sent + failed) else 0.0,
                "reply_rate": round(len(replies) / sent * 100, 1) if sent else 0.0,
            },
            "daily": [{"date": k, **by_day[k]} for k in sorted(by_day.keys())],
            "companies": [{"company": k, **v} for k, v in top_companies],
            "reply_categories": [{"category": k, "count": v} for k, v in sorted(cat_counts.items(), key=lambda kv: kv[1], reverse=True)],
        }
