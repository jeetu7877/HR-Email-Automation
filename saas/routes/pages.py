"""Authenticated HTML page routes — every page strictly scoped to current authenticated user."""

from __future__ import annotations

import datetime
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select

from saas.config import Settings
from saas.db import tenant_session
from saas.models import (
    EmailDraft,
    EmailSendHistory,
    EmailSyncHistory,
    EmailTemplate,
    FollowUpDraft,
    GmailConnection,
    HRContact,
    HRReply,
    ResumeFile,
    Subscription,
    UserProfile,
    UserSession,
    UserSetting,
)
from saas.plans import PLANS, get_plan
from saas.security import ensure_csrf_cookie, resolve_authenticated_user

router = APIRouter()


def _base_context(request: Request, active_nav: str, page_title: str, user, sess) -> Dict[str, Any]:
    settings: Settings = request.app.state.settings
    with tenant_session(request.app.state.session_factory, user.id) as db:
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        gmail = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id, GmailConnection.is_active.is_(True))).scalar_one_or_none()
        sub = db.execute(select(Subscription).where(Subscription.user_id == user.id)).scalar_one_or_none()
        user_settings = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        failed_count = db.execute(
            select(func.count(EmailSendHistory.id)).where(
                EmailSendHistory.user_id == user.id, EmailSendHistory.status == "Failed"
            )
        ).scalar() or 0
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
        effective_code = (
            "owner"
            if (settings.owner_email and user.email.lower() == settings.owner_email)
            else (sub.plan_code if sub else user.plan)
        )
        plan = get_plan(effective_code)

        return {
            "app_name": settings.app_name,
            "active_nav": active_nav,
            "page_title": page_title,
            "user": {"id": user.id, "email": user.email, "role": user.role, "is_verified": user.is_verified, "plan": plan.code},
            "profile": profile,
            "gmail": {
                "connected": bool(gmail),
                "email": gmail.gmail_email if gmail else "",
                "connected_at": gmail.connected_at if gmail else None,
                "has_send_scope": bool(gmail and "https://www.googleapis.com/auth/gmail.send" in (gmail.scopes or "")),
                "has_compose_scope": bool(gmail and "https://www.googleapis.com/auth/gmail.compose" in (gmail.scopes or "")),
                "has_readonly_scope": bool(gmail and "https://www.googleapis.com/auth/gmail.readonly" in (gmail.scopes or "")),
                "sync_enabled": bool(gmail and gmail.sync_enabled),
                "last_synced_at": gmail.last_synced_at if gmail else None,
                "last_sync_error": (gmail.last_sync_error if gmail else "") or "",
            },
            "plan": plan,
            "plans": PLANS,
            "user_settings": user_settings,
            "alert_count": failed_count,
            "unread_replies": unread_replies,
            "pending_approvals": pending_approvals,
            "followup_draft_count": followup_draft_count,
            "google_oauth_enabled": settings.google_oauth_configured,
            "ai_enabled": bool(settings.gemini_api_key),
            "current_session_id": sess.id,
        }


def _render_app_page(request: Request, template_name: str, active_nav: str, page_title: str, extra: Dict[str, Any] | None = None):
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login", status_code=302)
    user, sess = pair
    ctx = _base_context(request, active_nav, page_title, user, sess)
    if extra:
        ctx.update(extra)
    resp = request.app.state.templates.TemplateResponse(request=request, name=template_name, context=ctx)
    ensure_csrf_cookie(request, resp, request.app.state.settings)
    return resp


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login", status_code=302)
    user, _ = pair
    with tenant_session(request.app.state.session_factory, user.id) as db:
        total = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id)).scalar() or 0
        sent = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Sent")).scalar() or 0
        failed = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Failed")).scalar() or 0
        pending = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id, HRContact.status.in_(["Pending", "Draft", "Approved"]))).scalar() or 0
        approved = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id, HRContact.approved.is_(True), HRContact.status != "Sent")).scalar() or 0
        attempts = sent + failed
        success_rate = round((sent / attempts) * 100, 1) if attempts > 0 else 0.0
        recent = db.execute(
            select(EmailSendHistory)
            .where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live")
            .order_by(EmailSendHistory.sent_at.desc())
            .limit(8)
        ).scalars().all()
        today_start = datetime.datetime.now(datetime.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        sent_today = db.execute(
            select(func.count(EmailSendHistory.id)).where(
                EmailSendHistory.user_id == user.id,
                EmailSendHistory.send_mode == "live",
                EmailSendHistory.status == "Sent",
                EmailSendHistory.sent_at >= today_start,
            )
        ).scalar() or 0
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        checks = [
            ("Full Name", bool(profile and profile.full_name)),
            ("Institution", bool(profile and profile.institution)),
            ("LinkedIn URL", bool(profile and profile.linkedin_url.startswith("https://"))),
            ("GitHub URL", bool(profile and profile.github_url.startswith("https://"))),
            ("LeetCode URL", bool(profile and profile.leetcode_url.startswith("https://"))),
        ]
        pf_pct = int(sum(1 for _, ok in checks if ok) / len(checks) * 100)
        resumes_count = db.execute(select(func.count(ResumeFile.id)).where(ResumeFile.user_id == user.id)).scalar() or 0
        total_replies = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id)).scalar() or 0
        unread_replies = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.is_read.is_(False))).scalar() or 0
        interviews = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.category == "Interview Scheduled")).scalar() or 0
        reply_rate = round((total_replies / sent) * 100, 1) if sent > 0 else 0.0

    return _render_app_page(
        request, "dashboard.html", "dashboard", "Dashboard",
        {
            "stats": {
                "total": total, "sent": sent, "pending": pending, "failed": failed,
                "approved": approved, "sent_today": sent_today, "success_rate": success_rate,
                "resumes_count": resumes_count,
                "total_replies": total_replies,
                "unread_replies": unread_replies,
                "interviews": interviews,
                "reply_rate": reply_rate,
            },
            "recent": recent,
            "pf_checks": checks,
            "pf_pct": pf_pct,
        },
    )


@router.get("/contacts", response_class=HTMLResponse)
def contacts_page(request: Request):
    return _render_app_page(request, "contacts.html", "contacts", "HR Contacts")


@router.get("/resumes", response_class=HTMLResponse)
def resumes_page(request: Request):
    return _render_app_page(request, "resumes.html", "resumes", "Resume Manager")


@router.get("/composer", response_class=HTMLResponse)
def composer_page(request: Request):
    return _render_app_page(request, "composer.html", "composer", "Email Composer")


@router.get("/preview", response_class=HTMLResponse)
@router.get("/approvals", response_class=HTMLResponse)
def preview_page(request: Request):
    return _render_app_page(request, "preview.html", "approvals", "Email Approvals")


@router.get("/send-center", response_class=HTMLResponse)
def send_center_page(request: Request):
    return _render_app_page(request, "send_center.html", "send_center", "Send Center")


@router.get("/sent-emails", response_class=HTMLResponse)
def sent_emails_page(request: Request):
    return _render_app_page(request, "sent_emails.html", "sent_emails", "Sent Emails")


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request):
    return _render_app_page(request, "analytics.html", "analytics", "Analytics")


@router.get("/generator", response_class=HTMLResponse)
def generator_page(request: Request):
    return _render_app_page(request, "generator.html", "generator", "Personalized Email Generator")


@router.get("/replies", response_class=HTMLResponse)
def replies_page(request: Request):
    return _render_app_page(request, "replies.html", "replies", "HR Replies")


@router.get("/follow-ups", response_class=HTMLResponse)
def followups_page(request: Request):
    return _render_app_page(request, "followups.html", "followups", "Follow-up Drafts")


@router.get("/gmail", response_class=HTMLResponse)
def gmail_page(request: Request, msg: str = "", error: str = ""):
    settings: Settings = request.app.state.settings
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login", status_code=302)
    user, _ = pair
    with tenant_session(request.app.state.session_factory, user.id) as db:
        sync_runs = db.execute(
            select(EmailSyncHistory)
            .where(EmailSyncHistory.user_id == user.id)
            .order_by(EmailSyncHistory.started_at.desc())
            .limit(10)
        ).scalars().all()
    return _render_app_page(
        request, "gmail.html", "gmail", "Gmail Connection & Sync Settings",
        {
            "msg": msg,
            "error": error,
            "gmail_redirect_uri": settings.google_gmail_redirect_uri,
            "sync_runs": sync_runs,
            "sync_interval_minutes": max(1, settings.sync_interval_seconds // 60),
        },
    )


@router.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request):
    return _render_app_page(request, "profile.html", "profile", "Profile Settings")


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    pair = resolve_authenticated_user(request)
    if not pair:
        return RedirectResponse(url="/login", status_code=302)
    user, _ = pair
    with tenant_session(request.app.state.session_factory, user.id) as db:
        sessions = db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .order_by(UserSession.created_at.desc())
        ).scalars().all()
        templates_list = db.execute(
            select(EmailTemplate).where(EmailTemplate.user_id == user.id).order_by(EmailTemplate.created_at.desc())
        ).scalars().all()
    return _render_app_page(
        request, "settings.html", "settings", "Account Settings",
        {"sessions": sessions, "templates_list": templates_list},
    )
