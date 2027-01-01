"""Strictly tenant-isolated REST API routes (every query enforces current_user.id + PostgreSQL RLS + CSRF)."""

from __future__ import annotations

import datetime
import io
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from saas.config import Settings
from saas.crypto import SecretBox, hash_password, verify_password
from saas.db import system_session, tenant_session
from saas.followup_service import (
    generate_followups_for_user,
    mark_followup_not_needed,
    regenerate_followup_draft,
)
from saas.email_utils import (
    body_to_safe_html,
    build_personalized_email_body,
    extract_contacts_from_upload,
    extract_resume_excerpt,
    generate_ai_email_draft,
    send_via_gmail_api,
    validate_email_addr,
)
from saas.models import (
    Company,
    EmailCampaign,
    EmailDraft,
    EmailSendHistory,
    EmailSyncHistory,
    EmailTemplate,
    FollowUpDraft,
    GmailConnection,
    GmailThread,
    HRContact,
    HRReply,
    ResumeFile,
    Subscription,
    User,
    UserProfile,
    UserSession,
    UserSetting,
)
from saas.oauth import OAuthError, build_user_gmail_service
from saas.plans import get_plan
from saas.reply_tracker import sync_user_replies
from saas.security import enforce_rate_limit, log_audit, require_user, verify_csrf
from saas.storage import ResumeValidationError, read_resume_bytes, store_encrypted_resume

router = APIRouter(prefix="/api")


def _serialize_contact(c: HRContact, resume_map: dict[str, ResumeFile], sent_emails: set[str]) -> dict:
    res = resume_map.get(c.resume_id) if c.resume_id else None
    already_sent = c.normalized_email in sent_emails
    return {
        "id": c.id,
        "company_name": c.company_name,
        "hr_name": c.hr_name,
        "hr_email": c.hr_email,
        "designation": c.designation,
        "linkedin_url": c.linkedin_url,
        "company_website": c.company_website,
        "company_domain": c.company_domain,
        "job_role": c.job_role,
        "job_description": c.job_description,
        "notes": c.notes,
        "resume_id": c.resume_id,
        "resume_filename": res.filename if res else None,
        "resume_size": res.file_size if res else 0,
        "status": "HR Replied" if c.status == "HR Replied" else ("Sent" if already_sent else c.status),
        "already_sent": already_sent,
        "approved": bool(c.approved),
        "last_contacted_at": c.last_contacted_at.isoformat() if c.last_contacted_at else None,
        "last_error": c.last_error,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def _get_user_plan_and_usage(db, user: User, settings: Settings | None = None) -> tuple[Any, dict]:
    sub = db.execute(select(Subscription).where(Subscription.user_id == user.id)).scalar_one_or_none()
    if settings and settings.owner_email and user.email.lower() == settings.owner_email:
        plan = get_plan("owner")
    else:
        plan = get_plan(sub.plan_code if sub else user.plan)
    today_start = datetime.datetime.now(datetime.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    contacts_used = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id)).scalar() or 0
    resumes_used = db.execute(select(func.count(ResumeFile.id)).where(ResumeFile.user_id == user.id)).scalar() or 0
    emails_today = db.execute(
        select(func.count(EmailSendHistory.id)).where(
            EmailSendHistory.user_id == user.id,
            EmailSendHistory.send_mode == "live",
            EmailSendHistory.status == "Sent",
            EmailSendHistory.sent_at >= today_start,
        )
    ).scalar() or 0
    return plan, {"contacts": contacts_used, "resumes": resumes_used, "emails_today": emails_today}


# -------------------- CONTACTS --------------------
class ContactIn(BaseModel):
    company_name: str
    hr_email: str
    hr_name: str = ""
    designation: str = ""
    linkedin_url: str = ""
    company_website: str = ""
    company_domain: str = ""
    job_role: str = ""
    job_description: str = ""
    notes: str = ""
    resume_id: Optional[str] = None


@router.get("/contacts")
def list_contacts(request: Request, q: str = "", status_filter: str = "", company: str = "", sort: str = "newest"):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        order_col = HRContact.company_name.asc() if sort == "company" else (HRContact.created_at.asc() if sort == "oldest" else HRContact.created_at.desc())
        stmt = select(HRContact).where(HRContact.user_id == user.id).order_by(order_col)
        if status_filter and status_filter != "All":
            stmt = stmt.where(HRContact.status == status_filter)
        if company:
            stmt = stmt.where(HRContact.company_name == company)
        rows = db.execute(stmt).scalars().all()
        if q.strip():
            ql = q.strip().lower()
            rows = [r for r in rows if ql in r.company_name.lower() or ql in r.hr_email.lower() or ql in r.hr_name.lower()]
        resumes = {r.id: r for r in db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id)).scalars().all()}
        sent_set = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        companies = sorted({r.company_name for r in db.execute(select(HRContact).where(HRContact.user_id == user.id)).scalars().all()})
        return {"contacts": [_serialize_contact(c, resumes, sent_set) for c in rows], "companies": companies}


@router.post("/contacts", status_code=201)
def create_contact(request: Request, payload: ContactIn):
    user, _ = require_user(request)
    verify_csrf(request)
    ok, norm_email, err = validate_email_addr(payload.hr_email)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    if not payload.company_name.strip():
        raise HTTPException(status_code=400, detail="Company name is required.")

    with tenant_session(request.app.state.session_factory, user.id) as db:
        plan, usage = _get_user_plan_and_usage(db, user, request.app.state.settings)
        if usage["contacts"] >= plan.max_contacts:
            raise HTTPException(status_code=403, detail=f"Plan limit reached ({plan.max_contacts} contacts on {plan.name}).")
        dup = db.execute(
            select(HRContact).where(HRContact.user_id == user.id, HRContact.normalized_email == norm_email)
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(status_code=409, detail="This HR email already exists in your account.")

        resume_id = None
        if payload.resume_id:
            r = db.execute(select(ResumeFile).where(ResumeFile.id == payload.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
            if not r:
                raise HTTPException(status_code=404, detail="Selected resume not found.")
            resume_id = r.id
        else:
            def_r = db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id, ResumeFile.is_default.is_(True))).scalar_one_or_none()
            resume_id = def_r.id if def_r else None

        c = HRContact(
            user_id=user.id,
            company_name=payload.company_name.strip()[:200],
            hr_name=payload.hr_name.strip()[:160],
            hr_email=norm_email,
            normalized_email=norm_email,
            designation=payload.designation.strip()[:160],
            linkedin_url=payload.linkedin_url.strip()[:500],
            company_website=payload.company_website.strip()[:500],
            company_domain=payload.company_domain.strip()[:200],
            job_role=payload.job_role.strip()[:200],
            job_description=payload.job_description.strip()[:5000],
            notes=payload.notes.strip()[:2000],
            resume_id=resume_id,
        )
        db.add(c)
        db.flush()
        cid = c.id
    log_audit(request, "contact.created", user_id=user.id, resource=f"hr_contacts:{cid}")
    return {"ok": True, "id": cid}


@router.put("/contacts/{contact_id}")
def update_contact(request: Request, contact_id: str, payload: ContactIn):
    user, _ = require_user(request)
    verify_csrf(request)
    ok, norm_email, err = validate_email_addr(payload.hr_email)
    if not ok:
        raise HTTPException(status_code=400, detail=err)

    with tenant_session(request.app.state.session_factory, user.id) as db:
        c = db.execute(select(HRContact).where(HRContact.id == contact_id, HRContact.user_id == user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(status_code=404, detail="Contact not found.")
        if norm_email != c.normalized_email:
            dup = db.execute(select(HRContact).where(HRContact.user_id == user.id, HRContact.normalized_email == norm_email)).scalar_one_or_none()
            if dup:
                raise HTTPException(status_code=409, detail="Another contact already uses that email.")
        if payload.resume_id:
            r = db.execute(select(ResumeFile).where(ResumeFile.id == payload.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
            if not r:
                raise HTTPException(status_code=404, detail="Selected resume not found.")
            c.resume_id = r.id
        elif payload.resume_id == "":
            c.resume_id = None
        c.company_name = payload.company_name.strip()[:200]
        c.hr_name = payload.hr_name.strip()[:160]
        c.hr_email = norm_email
        c.normalized_email = norm_email
        c.designation = payload.designation.strip()[:160]
        c.linkedin_url = payload.linkedin_url.strip()[:500]
        c.company_website = payload.company_website.strip()[:500]
        c.company_domain = payload.company_domain.strip()[:200]
        c.job_role = payload.job_role.strip()[:200]
        c.job_description = payload.job_description.strip()[:5000]
        c.notes = payload.notes.strip()[:2000]
    return {"ok": True}


@router.delete("/contacts/all")
def delete_all_contacts(request: Request):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        contacts = db.execute(select(HRContact).where(HRContact.user_id == user.id)).scalars().all()
        deleted = len(contacts)
        for c in contacts:
            db.delete(c)
    log_audit(request, "contacts.deleted_all", user_id=user.id, resource="hr_contacts", details=f"deleted={deleted}")
    return {"ok": True, "deleted": deleted}


@router.delete("/contacts/{contact_id}")
def delete_contact(request: Request, contact_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        c = db.execute(select(HRContact).where(HRContact.id == contact_id, HRContact.user_id == user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(status_code=404, detail="Contact not found.")
        db.delete(c)
    return {"ok": True}


@router.post("/contacts/import")
async def import_contacts(request: Request, file: UploadFile = File(...)):
    user, _ = require_user(request)
    verify_csrf(request)
    settings: Settings = request.app.state.settings
    raw = await file.read()
    if len(raw) > settings.max_import_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Import file exceeds {settings.max_import_mb} MB.")
    try:
        parsed = extract_contacts_from_upload(file.filename or "", raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse file: {exc}")

    added = skipped = 0
    with tenant_session(request.app.state.session_factory, user.id) as db:
        plan, usage = _get_user_plan_and_usage(db, user, request.app.state.settings)
        existing = set(db.execute(select(HRContact.normalized_email).where(HRContact.user_id == user.id)).scalars().all())
        def_r = db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id, ResumeFile.is_default.is_(True))).scalar_one_or_none()
        remaining = max(0, plan.max_contacts - usage["contacts"])
        for row in parsed:
            em = row["hr_email"]
            if em in existing or remaining <= 0:
                skipped += 1
                continue
            existing.add(em)
            db.add(
                HRContact(
                    user_id=user.id,
                    company_name=row["company_name"],
                    hr_name=row["hr_name"],
                    hr_email=em,
                    normalized_email=em,
                    job_role=row["job_role"],
                    resume_id=def_r.id if def_r else None,
                )
            )
            added += 1
            remaining -= 1
    log_audit(request, "contacts.imported", user_id=user.id, resource="hr_contacts", details=f"added={added},skipped={skipped}")
    return {"ok": True, "added": added, "skipped": skipped, "parsed": len(parsed)}


@router.get("/contacts/export")
def export_contacts(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        rows = db.execute(select(HRContact).where(HRContact.user_id == user.id).order_by(HRContact.company_name.asc())).scalars().all()
        data = [
            {"Company Name": r.company_name, "HR Name": r.hr_name, "HR Email ID": r.hr_email, "Job Role": r.job_role, "Status": r.status, "Notes": r.notes}
            for r in rows
        ]
    buf = io.BytesIO()
    pd.DataFrame(data).to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="my_hr_contacts.xlsx"', "Cache-Control": "private, no-store"},
    )


class BulkDeleteIn(BaseModel):
    contact_ids: List[str]


@router.post("/contacts/bulk-delete")
def bulk_delete_contacts(request: Request, payload: BulkDeleteIn):
    user, _ = require_user(request)
    verify_csrf(request)
    if not payload.contact_ids:
        raise HTTPException(status_code=400, detail="No contacts selected.")
    with tenant_session(request.app.state.session_factory, user.id) as db:
        contacts = db.execute(
            select(HRContact).where(HRContact.user_id == user.id, HRContact.id.in_(payload.contact_ids))
        ).scalars().all()
        deleted = 0
        for c in contacts:
            db.delete(c)
            deleted += 1
    log_audit(request, "contacts.bulk_deleted", user_id=user.id, resource="hr_contacts", details=f"deleted={deleted}")
    return {"ok": True, "deleted": deleted}


class BulkAssignIn(BaseModel):
    contact_ids: List[str]
    resume_id: str
    only_unassigned: bool = True


@router.post("/contacts/bulk-assign-resume")
def bulk_assign_resume(request: Request, payload: BulkAssignIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(ResumeFile).where(ResumeFile.id == payload.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        contacts = db.execute(
            select(HRContact).where(HRContact.user_id == user.id, HRContact.id.in_(payload.contact_ids))
        ).scalars().all()
        updated = 0
        for c in contacts:
            if payload.only_unassigned and c.resume_id:
                continue
            c.resume_id = r.id
            updated += 1
    return {"ok": True, "updated": updated}


# -------------------- RESUMES (PRIVATE ENCRYPTED STORAGE) --------------------
@router.get("/resumes")
def list_resumes(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        rows = db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id).order_by(ResumeFile.uploaded_at.desc())).scalars().all()
        return {
            "resumes": [
                {
                    "id": r.id,
                    "label": r.label,
                    "category": r.category,
                    "filename": r.filename,
                    "file_size": r.file_size,
                    "is_default": r.is_default,
                    "uploaded_at": r.uploaded_at.isoformat() if r.uploaded_at else None,
                    "download_url": f"/api/resumes/{r.id}/download",
                    "preview_url": f"/api/resumes/{r.id}/preview",
                }
                for r in rows
            ]
        }


@router.post("/resumes", status_code=201)
async def upload_resume(
    request: Request,
    file: UploadFile = File(...),
    label: str = Form("Resume"),
    category: str = Form("General"),
    set_default: bool = Form(False),
):
    user, _ = require_user(request)
    verify_csrf(request)
    settings: Settings = request.app.state.settings
    box: SecretBox = request.app.state.secret_box
    raw = await file.read()
    try:
        stored = store_encrypted_resume(box, user.id, file.filename or "resume.pdf", raw, max_mb=settings.max_resume_mb)
    except ResumeValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    with tenant_session(request.app.state.session_factory, user.id) as db:
        plan, usage = _get_user_plan_and_usage(db, user, request.app.state.settings)
        if usage["resumes"] >= plan.max_resumes:
            raise HTTPException(status_code=403, detail=f"Plan limit reached ({plan.max_resumes} resumes on {plan.name}).")
        make_default = set_default or usage["resumes"] == 0
        if make_default:
            for existing in db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id, ResumeFile.is_default.is_(True))).scalars().all():
                existing.is_default = False
        r = ResumeFile(
            user_id=user.id,
            label=(label or "Resume").strip()[:160],
            category=(category or "General").strip()[:80],
            is_default=make_default,
            **stored,
        )
        db.add(r)
        db.flush()
        rid = r.id
    log_audit(request, "resume.uploaded", user_id=user.id, resource=f"resume_files:{rid}")
    return {"ok": True, "id": rid, "filename": stored["filename"]}


@router.get("/resumes/{resume_id}/download")
def download_resume(request: Request, resume_id: str):
    user, _ = require_user(request)
    box: SecretBox = request.app.state.secret_box
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(ResumeFile).where(ResumeFile.id == resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        pdf_bytes = read_resume_bytes(box, r)
        fname = r.filename
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/resumes/{resume_id}/preview")
def preview_resume(request: Request, resume_id: str):
    user, _ = require_user(request)
    box: SecretBox = request.app.state.secret_box
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(ResumeFile).where(ResumeFile.id == resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        pdf_bytes = read_resume_bytes(box, r)
        fname = r.filename
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{fname}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/resumes/{resume_id}/default")
def set_default_resume(request: Request, resume_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        target = db.execute(select(ResumeFile).where(ResumeFile.id == resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not target:
            raise HTTPException(status_code=404, detail="Resume not found.")
        for r in db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id)).scalars().all():
            r.is_default = r.id == target.id
    return {"ok": True}


@router.post("/resumes/{resume_id}/replace")
async def replace_resume(request: Request, resume_id: str, file: UploadFile = File(...)):
    user, _ = require_user(request)
    verify_csrf(request)
    settings: Settings = request.app.state.settings
    box: SecretBox = request.app.state.secret_box
    raw = await file.read()
    try:
        stored = store_encrypted_resume(box, user.id, file.filename or "resume.pdf", raw, max_mb=settings.max_resume_mb)
    except ResumeValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(ResumeFile).where(ResumeFile.id == resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        r.filename = stored["filename"]
        r.encrypted_content = stored["encrypted_content"]
        r.file_size = stored["file_size"]
        r.sha256_hash = stored["sha256_hash"]
        r.uploaded_at = datetime.datetime.now(datetime.timezone.utc)
    log_audit(request, "resume.replaced", user_id=user.id, resource=f"resume_files:{resume_id}")
    return {"ok": True, "filename": stored["filename"], "file_size": stored["file_size"]}


@router.delete("/resumes/{resume_id}")
def delete_resume(request: Request, resume_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(ResumeFile).where(ResumeFile.id == resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        db.delete(r)
    return {"ok": True}


# -------------------- DRAFTS, AI GENERATION & APPROVAL --------------------
class DraftIn(BaseModel):
    contact_id: str
    subject: str
    body: str
    resume_id: Optional[str] = None
    approve: bool = False


class AIGenerateIn(BaseModel):
    contact_id: str
    tone: str = "professional"


@router.post("/drafts/generate")
def ai_generate_draft(request: Request, payload: AIGenerateIn):
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "ai_gen", 30, 60, user_key=user.id)
    settings: Settings = request.app.state.settings
    box: SecretBox = request.app.state.secret_box
    with tenant_session(request.app.state.session_factory, user.id) as db:
        c = db.execute(select(HRContact).where(HRContact.id == payload.contact_id, HRContact.user_id == user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(status_code=404, detail="Contact not found.")
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        resume_excerpt = ""
        if c.resume_id:
            rf = db.execute(select(ResumeFile).where(ResumeFile.id == c.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
            if rf and rf.encrypted_content:
                try:
                    resume_excerpt = extract_resume_excerpt(read_resume_bytes(box, rf))
                except Exception:
                    pass
        subj, body, source = generate_ai_email_draft(
            settings,
            c.company_name,
            c.hr_name,
            c.job_role,
            profile,
            tone=payload.tone,
            company_website=c.company_website,
            job_description=c.job_description,
            resume_excerpt=resume_excerpt,
        )
        # Save generated draft cleanly as Draft (NOT approved automatically!)
        d = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
        safe_html = body_to_safe_html(body)
        if d:
            d.subject = subj[:300]
            d.body = body
            d.body_html = safe_html
            d.personalization_status = "Generated"
            d.generation_source = source
            d.approved = False
        else:
            db.add(
                EmailDraft(
                    user_id=user.id,
                    contact_id=c.id,
                    subject=subj[:300],
                    body=body,
                    body_html=safe_html,
                    resume_id=c.resume_id,
                    personalization_status="Generated",
                    generation_source=source,
                    approved=False,
                )
            )
        if c.status != "Sent":
            c.approved = False
            c.status = "Draft"
    return {"ok": True, "subject": subj, "body": body, "source": source, "personalization_status": "Generated"}


class BatchGenerateIn(BaseModel):
    contact_ids: List[str] = []
    tone: str = "professional"


@router.get("/drafts")
def list_personalized_drafts(request: Request):
    """Return company-wise personalized preview table strictly for current user."""
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        contacts = db.execute(select(HRContact).where(HRContact.user_id == user.id).order_by(HRContact.created_at.desc())).scalars().all()
        drafts = {d.contact_id: d for d in db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id)).scalars().all()}
        resumes = {r.id: r for r in db.execute(select(ResumeFile).where(ResumeFile.user_id == user.id)).scalars().all()}
        sent_set = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        rows = []
        for c in contacts:
            d = drafts.get(c.id)
            rf = resumes.get(c.resume_id) if c.resume_id else None
            already_sent = c.normalized_email in sent_set
            has_draft = bool(d and d.subject.strip() and d.body.strip())
            is_approved = bool(d.approved if d else c.approved) and not already_sent
            p_status = "Sent" if already_sent else ("Approved" if is_approved else (d.personalization_status if d else "Not Generated"))
            snippet = " ".join((d.body if d else "").split())[:130]
            rows.append({
                "contact_id": c.id,
                "company_name": c.company_name,
                "hr_name": c.hr_name,
                "hr_email": c.hr_email,
                "job_role": c.job_role,
                "company_website": c.company_website,
                "subject": d.subject if d else "",
                "body_preview": snippet,
                "has_draft": has_draft,
                "personalization_status": p_status,
                "generation_source": d.generation_source if d else "",
                "approved": is_approved,
                "approved_at": d.approved_at.isoformat() if (d and d.approved_at) else None,
                "already_sent": already_sent,
                "resume_id": rf.id if rf else None,
                "resume_filename": rf.filename if rf else None,
                "resume_size": rf.file_size if rf else 0,
                "ready_to_approve": bool(not already_sent and has_draft and rf),
            })
        return {"drafts": rows}


@router.post("/drafts/generate-batch")
def ai_generate_batch(request: Request, payload: BatchGenerateIn):
    """Generate UNIQUE company-specific emails for selected or all unsent contacts (never auto-sends!)."""
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "ai_batch", 10, 60, user_key=user.id)
    settings: Settings = request.app.state.settings
    box: SecretBox = request.app.state.secret_box

    generated = 0
    with tenant_session(request.app.state.session_factory, user.id) as db:
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        sent_set = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        if payload.contact_ids:
            contacts = db.execute(
                select(HRContact).where(HRContact.user_id == user.id, HRContact.id.in_(payload.contact_ids))
            ).scalars().all()
        else:
            contacts = db.execute(select(HRContact).where(HRContact.user_id == user.id)).scalars().all()

        resume_excerpt_cache: dict[str, str] = {}
        for c in contacts:
            if c.normalized_email in sent_set or c.status == "Sent":
                continue
            excerpt = ""
            if c.resume_id:
                if c.resume_id not in resume_excerpt_cache:
                    rf = db.execute(select(ResumeFile).where(ResumeFile.id == c.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
                    try:
                        resume_excerpt_cache[c.resume_id] = extract_resume_excerpt(read_resume_bytes(box, rf)) if (rf and rf.encrypted_content) else ""
                    except Exception:
                        resume_excerpt_cache[c.resume_id] = ""
                excerpt = resume_excerpt_cache[c.resume_id]

            subj, body, source = generate_ai_email_draft(
                settings,
                c.company_name,
                c.hr_name,
                c.job_role,
                profile,
                tone=payload.tone,
                company_website=c.company_website,
                job_description=c.job_description,
                resume_excerpt=excerpt,
            )
            safe_html = body_to_safe_html(body)
            d = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
            if d:
                d.subject = subj[:300]
                d.body = body
                d.body_html = safe_html
                d.resume_id = c.resume_id
                d.personalization_status = "Generated"
                d.generation_source = source
                d.approved = False
            else:
                db.add(
                    EmailDraft(
                        user_id=user.id,
                        contact_id=c.id,
                        subject=subj[:300],
                        body=body,
                        body_html=safe_html,
                        resume_id=c.resume_id,
                        personalization_status="Generated",
                        generation_source=source,
                        approved=False,
                    )
                )
            c.approved = False
            c.status = "Draft"
            generated += 1
    log_audit(request, "drafts.generated_batch", user_id=user.id, resource="email_drafts", details=f"generated={generated}")
    return {"ok": True, "generated": generated}


class BatchApproveIn(BaseModel):
    contact_ids: List[str] = []
    approve: bool = True


@router.post("/drafts/approve-batch")
def approve_drafts_batch(request: Request, payload: BatchApproveIn):
    """Approve or unapprove contacts WITHOUT modifying or overwriting their personalized subject/body."""
    user, _ = require_user(request)
    verify_csrf(request)

    approved_count = 0
    unapproved_count = 0
    missing_pdf = 0
    missing_draft = 0
    skipped_sent = 0
    now = datetime.datetime.now(datetime.timezone.utc)

    with tenant_session(request.app.state.session_factory, user.id) as db:
        sent_set = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        if payload.contact_ids:
            contacts = db.execute(
                select(HRContact).where(HRContact.user_id == user.id, HRContact.id.in_(payload.contact_ids))
            ).scalars().all()
        else:
            contacts = db.execute(select(HRContact).where(HRContact.user_id == user.id)).scalars().all()

        drafts = {
            d.contact_id: d
            for d in db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id)).scalars().all()
        }

        for c in contacts:
            if c.normalized_email in sent_set or c.status == "Sent":
                skipped_sent += 1
                continue
            d = drafts.get(c.id)
            if payload.approve:
                has_draft = bool(d and (d.subject or "").strip() and (d.body or "").strip())
                if not has_draft:
                    missing_draft += 1
                    continue
                if not c.resume_id:
                    missing_pdf += 1
                    continue
                # STRICTLY preserve d.subject, d.body, d.body_html! Only toggle approval.
                d.approved = True
                d.approved_at = now
                d.resume_id = c.resume_id
                c.approved = True
                c.status = "Approved"
                approved_count += 1
            else:
                if d:
                    d.approved = False
                    d.approved_at = None
                c.approved = False
                if c.status == "Approved":
                    c.status = "Draft"
                unapproved_count += 1

    log_audit(
        request,
        "drafts.approved_batch" if payload.approve else "drafts.unapproved_batch",
        user_id=user.id,
        resource="email_drafts",
        details=f"approved={approved_count},unapproved={unapproved_count},missing_pdf={missing_pdf},missing_draft={missing_draft}",
    )
    return {
        "ok": True,
        "approved": approved_count,
        "unapproved": unapproved_count,
        "missing_pdf": missing_pdf,
        "missing_draft": missing_draft,
        "skipped_sent": skipped_sent,
    }


@router.get("/drafts/{contact_id}")
def get_draft(request: Request, contact_id: str):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        c = db.execute(select(HRContact).where(HRContact.id == contact_id, HRContact.user_id == user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(status_code=404, detail="Contact not found.")
        d = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        default_tpl = db.execute(
            select(EmailTemplate).where(EmailTemplate.user_id == user.id, EmailTemplate.is_default.is_(True)).order_by(EmailTemplate.created_at.desc())
        ).scalars().first()
        res_id = (d.resume_id if d and d.resume_id else c.resume_id)
        resume = db.execute(select(ResumeFile).where(ResumeFile.id == res_id, ResumeFile.user_id == user.id)).scalar_one_or_none() if res_id else None
        subj = d.subject if d else (default_tpl.subject if default_tpl else (uset.default_subject if uset else f"Application for Software Engineering Internship – {(profile.full_name if profile else '') or 'Candidate'}"))
        body = d.body if d else build_personalized_email_body(c.company_name, profile, hr_name=c.hr_name, job_role=c.job_role, template_body=default_tpl.body if default_tpl else "")
        return {
            "contact": {"id": c.id, "company_name": c.company_name, "hr_name": c.hr_name, "hr_email": c.hr_email, "job_role": c.job_role, "status": c.status},
            "subject": subj,
            "body": body,
            "body_html": d.body_html if d and d.body_html else body_to_safe_html(body),
            "approved": bool(d.approved if d else c.approved),
            "resume": {"id": resume.id, "filename": resume.filename, "file_size": resume.file_size} if resume else None,
        }


@router.post("/drafts")
def save_draft(request: Request, payload: DraftIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        c = db.execute(select(HRContact).where(HRContact.id == payload.contact_id, HRContact.user_id == user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(status_code=404, detail="Contact not found.")
        already = db.execute(
            select(EmailSendHistory).where(
                EmailSendHistory.user_id == user.id,
                EmailSendHistory.normalized_email == c.normalized_email,
                EmailSendHistory.send_mode == "live",
                EmailSendHistory.status == "Sent",
            )
        ).scalar_one_or_none()
        if already:
            raise HTTPException(status_code=409, detail="Already sent to this HR email. Duplicate sending is blocked.")
        if payload.resume_id:
            r = db.execute(select(ResumeFile).where(ResumeFile.id == payload.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
            if not r:
                raise HTTPException(status_code=404, detail="Selected resume not found.")
            c.resume_id = r.id
        if payload.approve and not c.resume_id:
            raise HTTPException(status_code=400, detail="Assign a PDF resume before approving this email.")

        d = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
        safe_html = body_to_safe_html(payload.body)
        now = datetime.datetime.now(datetime.timezone.utc)
        if d:
            d.subject = payload.subject.strip()[:300]
            d.body = payload.body
            d.body_html = safe_html
            d.resume_id = c.resume_id
            d.approved = payload.approve
            d.approved_at = now if payload.approve else None
        else:
            db.add(
                EmailDraft(
                    user_id=user.id,
                    contact_id=c.id,
                    subject=payload.subject.strip()[:300],
                    body=payload.body,
                    body_html=safe_html,
                    resume_id=c.resume_id,
                    approved=payload.approve,
                    approved_at=now if payload.approve else None,
                )
            )
        c.approved = payload.approve
        c.status = "Approved" if payload.approve else "Draft"
    return {"ok": True, "approved": payload.approve}


class ApplyAllDraftIn(BaseModel):
    source_contact_id: Optional[str] = None
    subject: str
    body: str
    approve_eligible: bool = False


@router.post("/drafts/apply-all")
def apply_draft_to_all_unsent(request: Request, payload: ApplyAllDraftIn):
    """Save edited email as user's default master template and apply it to ALL unsent contacts."""
    user, _ = require_user(request)
    verify_csrf(request)
    clean_subj = (payload.subject or "").strip()[:300]
    clean_body = (payload.body or "").strip()
    if not clean_subj or not clean_body:
        raise HTTPException(status_code=400, detail="Subject and email body are required.")

    with tenant_session(request.app.state.session_factory, user.id) as db:
        # If editing from a specific contact, generalize that contact's company name to {company_name}
        tpl_body = clean_body
        tpl_subj = clean_subj
        if payload.source_contact_id:
            src_c = db.execute(
                select(HRContact).where(HRContact.id == payload.source_contact_id, HRContact.user_id == user.id)
            ).scalar_one_or_none()
            if src_c and src_c.company_name and src_c.company_name.strip() and "{company_name}" not in tpl_body:
                import re
                comp_esc = re.escape(src_c.company_name.strip())
                tpl_body = re.sub(comp_esc, "{company_name}", tpl_body, flags=re.IGNORECASE)
                tpl_subj = re.sub(comp_esc, "{company_name}", tpl_subj, flags=re.IGNORECASE)

        # Save / update user's single default EmailTemplate
        existing_tpls = db.execute(
            select(EmailTemplate).where(EmailTemplate.user_id == user.id, EmailTemplate.is_default.is_(True))
        ).scalars().all()
        if existing_tpls:
            main_tpl = existing_tpls[0]
            main_tpl.subject = tpl_subj
            main_tpl.body = tpl_body
            for extra in existing_tpls[1:]:
                extra.is_default = False
        else:
            db.add(EmailTemplate(user_id=user.id, name="Master Outreach Template", subject=tpl_subj, body=tpl_body, is_default=True))

        # Update default_subject in user_settings too
        uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        if uset:
            uset.default_subject = tpl_subj[:300]

        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        already_sent = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        contacts = db.execute(select(HRContact).where(HRContact.user_id == user.id)).scalars().all()
        now = datetime.datetime.now(datetime.timezone.utc)
        updated = approved_count = missing_pdf = 0

        for c in contacts:
            if c.normalized_email in already_sent or c.status == "Sent":
                continue
            final_subj = tpl_subj.replace("{company_name}", c.company_name).replace("{hr_name}", c.hr_name or f"{c.company_name} Hiring Team")[:300]
            final_body = build_personalized_email_body(c.company_name, profile, hr_name=c.hr_name, job_role=c.job_role, template_body=tpl_body)
            final_html = body_to_safe_html(final_body)
            can_approve = bool(payload.approve_eligible and c.resume_id)

            d = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
            if d:
                d.subject = final_subj
                d.body = final_body
                d.body_html = final_html
                d.resume_id = c.resume_id
                if payload.approve_eligible:
                    d.approved = can_approve
                    d.approved_at = now if can_approve else None
            else:
                db.add(
                    EmailDraft(
                        user_id=user.id,
                        contact_id=c.id,
                        subject=final_subj,
                        body=final_body,
                        body_html=final_html,
                        resume_id=c.resume_id,
                        approved=can_approve,
                        approved_at=now if can_approve else None,
                    )
                )
            if payload.approve_eligible:
                c.approved = can_approve
                c.status = "Approved" if can_approve else "Draft"
                if can_approve:
                    approved_count += 1
                else:
                    missing_pdf += 1
            elif not c.approved:
                c.status = "Draft"
            updated += 1

    log_audit(request, "draft.applied_all", user_id=user.id, resource="email_templates", details=f"updated={updated},approved={approved_count}")
    return {"ok": True, "updated": updated, "approved": approved_count, "missing_pdf": missing_pdf}


# -------------------- SEND CENTER (STRICT PER-USER GMAIL + DUPLICATE LOCK) --------------------
class SendBatchIn(BaseModel):
    mode: str = "selected"  # selected | all_unsent | retry
    contact_ids: List[str] = []


@router.post("/send/batch")
def send_batch(request: Request, payload: SendBatchIn):
    """Send approved individual emails strictly through THIS user's Gmail connection."""
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "send_batch", 10, 60, user_key=user.id)
    settings: Settings = request.app.state.settings
    box: SecretBox = request.app.state.secret_box

    results = []
    sent_count = failed_count = skipped_count = 0

    with tenant_session(request.app.state.session_factory, user.id) as db:
        gmail_conn = db.execute(
            select(GmailConnection).where(GmailConnection.user_id == user.id, GmailConnection.is_active.is_(True))
        ).scalar_one_or_none()
        if not gmail_conn:
            raise HTTPException(status_code=400, detail="Connect your Gmail account first before sending.")
        if "https://www.googleapis.com/auth/gmail.send" not in (gmail_conn.scopes or ""):
            raise HTTPException(
                status_code=403,
                detail="Your Gmail connection is missing the 'Send email on your behalf' permission. Go to Gmail Integration -> Reconnect Gmail and CHECK the send-email checkbox on Google's screen.",
            )
        try:
            gmail_svc = build_user_gmail_service(settings, box, gmail_conn, db)
        except OAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc))

        plan, usage = _get_user_plan_and_usage(db, user, settings)
        uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        effective_daily_limit = (
            plan.daily_email_limit
            if plan.code == "owner"
            else min(plan.daily_email_limit, uset.daily_send_limit if uset else plan.daily_email_limit)
        )
        remaining_quota = max(0, effective_daily_limit - usage["emails_today"])
        if remaining_quota <= 0:
            raise HTTPException(status_code=429, detail=f"Daily sending limit ({effective_daily_limit}) reached.")

        already_sent = set(
            db.execute(
                select(EmailSendHistory.normalized_email).where(
                    EmailSendHistory.user_id == user.id,
                    EmailSendHistory.send_mode == "live",
                    EmailSendHistory.status == "Sent",
                )
            ).scalars().all()
        )
        profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()

        if payload.mode == "all_unsent":
            candidates = db.execute(
                select(HRContact).where(HRContact.user_id == user.id, HRContact.approved.is_(True))
            ).scalars().all()
        elif payload.mode == "retry":
            candidates = db.execute(
                select(HRContact).where(HRContact.user_id == user.id, HRContact.status == "Failed")
            ).scalars().all()
        else:
            candidates = db.execute(
                select(HRContact).where(HRContact.user_id == user.id, HRContact.id.in_(payload.contact_ids))
            ).scalars().all()

        camp = EmailCampaign(user_id=user.id, name=f"{payload.mode.title()} Send ({datetime.datetime.now().strftime('%d %b %H:%M')})", mode=payload.mode, status="running", total_selected=len(candidates))
        db.add(camp)
        db.flush()

        for c in candidates:
            if sent_count >= remaining_quota:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Skipped", "reason": "Daily quota reached"})
                continue
            if c.normalized_email in already_sent:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Blocked", "reason": "Already Sent – Duplicate Sending Blocked"})
                continue
            if not c.approved:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Skipped", "reason": "Explicit approval required"})
                continue
            if not c.resume_id:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Skipped", "reason": "Missing assigned PDF"})
                continue
            resume = db.execute(select(ResumeFile).where(ResumeFile.id == c.resume_id, ResumeFile.user_id == user.id)).scalar_one_or_none()
            if not resume:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Skipped", "reason": "Resume not found"})
                continue
            draft = db.execute(select(EmailDraft).where(EmailDraft.user_id == user.id, EmailDraft.contact_id == c.id)).scalar_one_or_none()
            default_tpl = db.execute(
                select(EmailTemplate).where(EmailTemplate.user_id == user.id, EmailTemplate.is_default.is_(True)).order_by(EmailTemplate.created_at.desc())
            ).scalars().first()
            subj = draft.subject if draft else (
                default_tpl.subject.replace("{company_name}", c.company_name).replace("{hr_name}", c.hr_name or f"{c.company_name} Hiring Team")
                if default_tpl
                else (uset.default_subject if uset else f"Application for Software Engineering Internship – {(profile.full_name if profile else '')}")
            )
            body = draft.body if draft else build_personalized_email_body(
                c.company_name, profile, hr_name=c.hr_name, job_role=c.job_role, template_body=default_tpl.body if default_tpl else ""
            )
            bhtml = draft.body_html if draft and draft.body_html else body_to_safe_html(body)
            pdf_bytes = read_resume_bytes(box, resume)

            out = send_via_gmail_api(
                gmail_service=gmail_svc,
                to_email=c.hr_email,
                subject=subj,
                body_text=body,
                body_html=bhtml,
                pdf_bytes=pdf_bytes,
                attachment_filename=resume.filename,
                from_email=gmail_conn.gmail_email,
                max_retries=uset.max_send_retries if uset else 2,
            )
            now = datetime.datetime.now(datetime.timezone.utc)
            try:
                with db.begin_nested():
                    hist_row = EmailSendHistory(
                        user_id=user.id,
                        contact_id=c.id,
                        campaign_id=camp.id,
                        company_name=c.company_name,
                        recipient_email=c.hr_email,
                        normalized_email=c.normalized_email,
                        sender_gmail=gmail_conn.gmail_email,
                        subject=subj,
                        body=body,
                        body_html=bhtml,
                        resume_filename=resume.filename,
                        resume_id=resume.id,
                        send_mode="live",
                        status="Sent" if out.success else "Failed",
                        gmail_message_id=out.message_id,
                        gmail_thread_id=out.thread_id,
                        rfc_message_id=out.rfc_message_id,
                        error_message=out.error_message,
                        attempts=out.attempts,
                        sent_at=now,
                    )
                    db.add(hist_row)
                    db.flush()
                    if out.success and out.thread_id:
                        existing_th = db.execute(
                            select(GmailThread).where(
                                GmailThread.user_id == user.id,
                                GmailThread.gmail_thread_id == out.thread_id,
                            )
                        ).scalar_one_or_none()
                        if not existing_th:
                            db.add(
                                GmailThread(
                                    user_id=user.id,
                                    contact_id=c.id,
                                    sent_history_id=hist_row.id,
                                    gmail_thread_id=out.thread_id,
                                    subject=subj[:300],
                                    last_message_at=now,
                                )
                            )
                            db.flush()
            except IntegrityError:
                skipped_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Blocked", "reason": "Duplicate prevented by DB unique constraint"})
                continue

            if out.success:
                already_sent.add(c.normalized_email)
                c.status = "Sent"
                c.last_contacted_at = now
                c.last_error = ""
                sent_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Sent", "message_id": out.message_id})
            else:
                logger.warning("Send failed for %s: %s", c.hr_email, out.error_message)
                c.status = "Failed"
                c.last_error = out.error_message
                failed_count += 1
                results.append({"contact_id": c.id, "email": c.hr_email, "status": "Failed", "reason": out.error_message})
                if out.quota_exceeded:
                    break

        camp.sent_count = sent_count
        camp.failed_count = failed_count
        camp.skipped_count = skipped_count
        camp.status = "completed"
        camp.finished_at = datetime.datetime.now(datetime.timezone.utc)

    logger.info("Batch send completed user=%s mode=%s sent=%d failed=%d skipped=%d", user.id, payload.mode, sent_count, failed_count, skipped_count)

    log_audit(request, "campaign.sent", user_id=user.id, resource="email_campaigns", details=f"sent={sent_count},failed={failed_count},skipped={skipped_count}")
    return {"ok": True, "sent": sent_count, "failed": failed_count, "skipped": skipped_count, "results": results}


# -------------------- SENT EMAILS & ANALYTICS --------------------
@router.get("/history")
def list_history(request: Request, q: str = "", status_filter: str = ""):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        stmt = select(EmailSendHistory).where(EmailSendHistory.user_id == user.id).order_by(EmailSendHistory.sent_at.desc()).limit(500)
        if status_filter and status_filter != "All":
            stmt = stmt.where(EmailSendHistory.status == status_filter)
        rows = db.execute(stmt).scalars().all()
        if q.strip():
            ql = q.strip().lower()
            rows = [r for r in rows if ql in r.company_name.lower() or ql in r.recipient_email.lower() or ql in r.subject.lower()]
        return {
            "history": [
                {
                    "id": r.id,
                    "contact_id": r.contact_id,
                    "company_name": r.company_name,
                    "recipient_email": r.recipient_email,
                    "sender_gmail": r.sender_gmail,
                    "subject": r.subject,
                    "body": r.body,
                    "resume_filename": r.resume_filename,
                    "status": r.status,
                    "send_mode": r.send_mode,
                    "gmail_message_id": r.gmail_message_id,
                    "gmail_thread_id": r.gmail_thread_id,
                    "error_message": r.error_message,
                    "sent_at": r.sent_at.isoformat() if r.sent_at else None,
                }
                for r in rows
            ]
        }


# -------------------- HR REPLIES & GMAIL SYNC --------------------
@router.get("/replies")
def list_replies(request: Request, filter: str = "All", q: str = ""):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        stmt = select(HRReply).where(HRReply.user_id == user.id).order_by(HRReply.received_at.desc()).limit(300)
        if filter == "Unread":
            stmt = stmt.where(HRReply.is_read.is_(False))
        elif filter in ("Interested", "Interview Scheduled", "Resume Requested", "Rejected", "Other"):
            stmt = stmt.where(HRReply.category == filter)
        rows = db.execute(stmt).scalars().all()
        if q.strip():
            ql = q.strip().lower()
            rows = [r for r in rows if ql in r.company_name.lower() or ql in r.hr_email.lower() or ql in r.subject.lower() or ql in r.reply_body.lower()]
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id)).scalar_one_or_none()
        unread_total = db.execute(select(func.count(HRReply.id)).where(HRReply.user_id == user.id, HRReply.is_read.is_(False))).scalar() or 0
        return {
            "replies": [
                {
                    "id": r.id,
                    "contact_id": r.contact_id,
                    "company_name": r.company_name,
                    "hr_name": r.hr_name,
                    "hr_email": r.hr_email,
                    "subject": r.subject,
                    "category": r.category,
                    "summary": r.summary,
                    "is_read": r.is_read,
                    "matched_by": r.matched_by,
                    "gmail_thread_id": r.gmail_thread_id,
                    "gmail_url": f"https://mail.google.com/mail/u/0/#inbox/{r.gmail_thread_id}" if r.gmail_thread_id else "https://mail.google.com/",
                    "received_at": r.received_at.isoformat() if r.received_at else None,
                }
                for r in rows
            ],
            "unread_total": unread_total,
            "last_synced_at": conn.last_synced_at.isoformat() if (conn and conn.last_synced_at) else None,
            "last_sync_error": (conn.last_sync_error if conn else "") or "",
        }


@router.get("/replies/{reply_id}")
def get_reply_detail(request: Request, reply_id: str):
    """Fetch complete HR reply + original sent email and mark unread reply as Read."""
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(HRReply).where(HRReply.id == reply_id, HRReply.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Reply not found.")
        if not r.is_read:
            r.is_read = True
        return {
            "id": r.id,
            "company_name": r.company_name,
            "hr_name": r.hr_name,
            "hr_email": r.hr_email,
            "subject": r.subject,
            "reply_body": r.reply_body,
            "original_subject": r.original_subject,
            "original_body": r.original_body,
            "category": r.category,
            "summary": r.summary,
            "matched_by": r.matched_by,
            "is_read": r.is_read,
            "gmail_thread_id": r.gmail_thread_id,
            "gmail_url": f"https://mail.google.com/mail/u/0/#inbox/{r.gmail_thread_id}" if r.gmail_thread_id else "https://mail.google.com/",
            "received_at": r.received_at.isoformat() if r.received_at else None,
        }


class ReplyReadIn(BaseModel):
    is_read: bool


@router.post("/replies/{reply_id}/read")
def set_reply_read(request: Request, reply_id: str, payload: ReplyReadIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        r = db.execute(select(HRReply).where(HRReply.id == reply_id, HRReply.user_id == user.id)).scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Reply not found.")
        r.is_read = payload.is_read
    return {"ok": True, "is_read": r.is_read}


@router.post("/replies/sync")
def trigger_reply_sync(request: Request):
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "reply_sync", 6, 60, user_key=user.id)
    res = sync_user_replies(
        request.app.state.settings,
        request.app.state.secret_box,
        request.app.state.session_factory,
        user.id,
        sync_type="manual",
    )
    return res


@router.get("/sync/history")
def list_sync_history(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        runs = db.execute(
            select(EmailSyncHistory).where(EmailSyncHistory.user_id == user.id).order_by(EmailSyncHistory.started_at.desc()).limit(25)
        ).scalars().all()
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id)).scalar_one_or_none()
        return {
            "last_synced_at": conn.last_synced_at.isoformat() if (conn and conn.last_synced_at) else None,
            "last_sync_error": (conn.last_sync_error if conn else "") or "",
            "sync_enabled": bool(conn.sync_enabled) if conn else False,
            "runs": [
                {
                    "id": x.id,
                    "sync_type": x.sync_type,
                    "status": x.status,
                    "messages_checked": x.messages_checked,
                    "replies_found": x.replies_found,
                    "error_message": x.error_message,
                    "started_at": x.started_at.isoformat() if x.started_at else None,
                }
                for x in runs
            ],
        }


class SyncSettingsIn(BaseModel):
    sync_enabled: bool


@router.post("/gmail/sync-settings")
def update_sync_settings(request: Request, payload: SyncSettingsIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        conn = db.execute(select(GmailConnection).where(GmailConnection.user_id == user.id)).scalar_one_or_none()
        if not conn:
            raise HTTPException(status_code=404, detail="Gmail not connected.")
        conn.sync_enabled = payload.sync_enabled
    return {"ok": True, "sync_enabled": payload.sync_enabled}


@router.get("/analytics")
def get_analytics(request: Request):
    user, _ = require_user(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        total = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id)).scalar() or 0
        sent = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Sent")).scalar() or 0
        failed = db.execute(select(func.count(EmailSendHistory.id)).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live", EmailSendHistory.status == "Failed")).scalar() or 0
        pending = db.execute(select(func.count(HRContact.id)).where(HRContact.user_id == user.id, HRContact.status.in_(["Pending", "Draft", "Approved"]))).scalar() or 0
        hist = db.execute(select(EmailSendHistory).where(EmailSendHistory.user_id == user.id, EmailSendHistory.send_mode == "live")).scalars().all()
        by_day: dict[str, dict[str, int]] = {}
        by_company: dict[str, int] = {}
        for h in hist:
            day = h.sent_at.strftime("%Y-%m-%d") if h.sent_at else "unknown"
            by_day.setdefault(day, {"sent": 0, "failed": 0})
            if h.status == "Sent":
                by_day[day]["sent"] += 1
                by_company[h.company_name or "Unknown"] = by_company.get(h.company_name or "Unknown", 0) + 1
            elif h.status == "Failed":
                by_day[day]["failed"] += 1
        top_companies = sorted(by_company.items(), key=lambda kv: kv[1], reverse=True)[:10]
        return {
            "totals": {"total": total, "sent": sent, "failed": failed, "pending": pending, "success_rate": round(sent / (sent + failed) * 100, 1) if (sent + failed) else 0.0},
            "daily": [{"date": k, **by_day[k]} for k in sorted(by_day.keys())],
            "companies": [{"company": k, "count": v} for k, v in top_companies],
        }


# -------------------- PROFILE, SETTINGS, TEMPLATES & SESSIONS --------------------
class ProfileIn(BaseModel):
    full_name: str = ""
    phone: str = ""
    institution: str = ""
    degree: str = ""
    branch: str = ""
    graduation_year: str = ""
    cgpa: str = ""
    skills: str = ""
    projects: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    leetcode_url: str = ""
    signature: str = ""


@router.post("/profile")
def save_profile(request: Request, payload: ProfileIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        p = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one_or_none()
        if not p:
            p = UserProfile(user_id=user.id)
            db.add(p)
        for field in ("full_name", "phone", "institution", "degree", "branch", "graduation_year", "cgpa", "skills", "projects", "linkedin_url", "github_url", "leetcode_url", "signature"):
            setattr(p, field, getattr(payload, field).strip())
    return {"ok": True}


class SettingsIn(BaseModel):
    default_subject: str
    daily_send_limit: int
    batch_send_limit: int
    send_delay_seconds: int
    max_send_retries: int
    notify_on_batch_complete: bool = True
    notify_on_failure: bool = True


@router.post("/settings")
def save_settings(request: Request, payload: SettingsIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        plan, _ = _get_user_plan_and_usage(db, user, request.app.state.settings)
        us = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        if not us:
            us = UserSetting(user_id=user.id)
            db.add(us)
        us.default_subject = payload.default_subject.strip()[:300]
        us.daily_send_limit = max(1, min(payload.daily_send_limit, plan.daily_email_limit))
        us.batch_send_limit = max(1, min(payload.batch_send_limit, 100))
        us.send_delay_seconds = max(1, min(payload.send_delay_seconds, 300))
        us.max_send_retries = max(0, min(payload.max_send_retries, 3))
        us.notify_on_batch_complete = payload.notify_on_batch_complete
        us.notify_on_failure = payload.notify_on_failure
    return {"ok": True}


class PasswordChangeIn(BaseModel):
    current_password: str = ""
    new_password: str


@router.post("/account/password")
def change_password(request: Request, payload: PasswordChangeIn):
    user, sess = require_user(request)
    verify_csrf(request)
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")
    with system_session(request.app.state.session_factory) as db:
        u = db.execute(select(User).where(User.id == user.id)).scalar_one_or_none()
        if not u:
            raise HTTPException(status_code=404, detail="User not found.")
        if u.password_hash and not verify_password(payload.current_password, u.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        u.password_hash = hash_password(payload.new_password)
        # Revoke all OTHER sessions
        others = db.execute(
            select(UserSession).where(UserSession.user_id == user.id, UserSession.id != sess.id, UserSession.revoked_at.is_(None))
        ).scalars().all()
        now = datetime.datetime.now(datetime.timezone.utc)
        for o in others:
            o.revoked_at = now
    log_audit(request, "account.password_changed", user_id=user.id, resource="users")
    return {"ok": True}


@router.delete("/account/sessions/{session_id}")
def revoke_session(request: Request, session_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        s = db.execute(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id)).scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Session not found.")
        s.revoked_at = datetime.datetime.now(datetime.timezone.utc)
    return {"ok": True}


@router.get("/health")
def api_health(request: Request):
    return {"status": "ok", "app": request.app.state.settings.app_name, "db_dialect": request.app.state.engine.dialect.name}


# -------------------- AUTOMATED FOLLOW-UP DRAFTS (NEVER AUTO-SENDS) --------------------
class FollowUpSettingsIn(BaseModel):
    followup_enabled: bool = True
    followup_delay_days: int = 5


@router.get("/followups")
def list_followups(request: Request, status_filter: str = "All"):
    user, _ = require_user(request)
    settings: Settings = request.app.state.settings
    now = datetime.datetime.now(datetime.timezone.utc)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        conn = db.execute(
            select(GmailConnection).where(GmailConnection.user_id == user.id, GmailConnection.is_active.is_(True))
        ).scalar_one_or_none()
        stmt = select(FollowUpDraft).where(FollowUpDraft.user_id == user.id).order_by(FollowUpDraft.created_at.desc())
        if status_filter and status_filter != "All":
            stmt = stmt.where(FollowUpDraft.status == status_filter)
        rows = db.execute(stmt).scalars().all()
        items = []
        for f in rows:
            sent_at = f.original_sent_at
            if sent_at and sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=datetime.timezone.utc)
            days_no_reply = max(0, (now - sent_at).days) if sent_at else 0
            open_url = (
                f"https://mail.google.com/mail/u/0/#drafts/{f.gmail_draft_message_id}"
                if f.gmail_draft_message_id
                else (f"https://mail.google.com/mail/u/0/#all/{f.gmail_thread_id}" if f.gmail_thread_id else "https://mail.google.com/mail/u/0/#drafts")
            )
            items.append({
                "id": f.id,
                "sent_history_id": f.sent_history_id,
                "company_name": f.company_name,
                "hr_name": f.hr_name,
                "hr_email": f.hr_email,
                "job_role": f.job_role,
                "cycle_number": f.cycle_number,
                "original_sent_at": sent_at.isoformat() if sent_at else None,
                "original_subject": f.original_subject,
                "days_without_reply": days_no_reply,
                "subject": f.subject,
                "body": f.body,
                "gmail_draft_id": f.gmail_draft_id,
                "gmail_thread_id": f.gmail_thread_id,
                "gmail_open_url": open_url,
                "generation_source": f.generation_source,
                "status": f.status,
                "error_message": f.error_message,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            })
        return {
            "followups": items,
            "settings": {
                "followup_enabled": bool(uset.followup_enabled) if uset else True,
                "followup_delay_days": int(uset.followup_delay_days) if uset else settings.followup_default_delay_days,
            },
            "has_compose_scope": bool(conn and "https://www.googleapis.com/auth/gmail.compose" in (conn.scopes or "")),
            "gmail_connected": bool(conn),
        }


@router.patch("/followups/settings")
def update_followup_settings(request: Request, payload: FollowUpSettingsIn):
    user, _ = require_user(request)
    verify_csrf(request)
    with tenant_session(request.app.state.session_factory, user.id) as db:
        uset = db.execute(select(UserSetting).where(UserSetting.user_id == user.id)).scalar_one_or_none()
        if not uset:
            uset = UserSetting(user_id=user.id)
            db.add(uset)
        uset.followup_enabled = payload.followup_enabled
        uset.followup_delay_days = max(1, min(90, int(payload.followup_delay_days)))
        return {"ok": True, "followup_enabled": uset.followup_enabled, "followup_delay_days": uset.followup_delay_days}


@router.post("/followups/run")
def run_followup_check(request: Request):
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "followup_run", 6, 60, user_key=user.id)
    res = generate_followups_for_user(
        request.app.state.settings,
        request.app.state.secret_box,
        request.app.state.session_factory,
        user.id,
    )
    if not res.get("ok"):
        return JSONResponse(status_code=400, content=res)
    log_audit(request, "followups.generated", user_id=user.id, resource="follow_up_drafts", details=f"created={res['created']},cancelled={res['cancelled']},errors={res['errors']}")
    return res


@router.post("/followups/{followup_id}/regenerate")
def regenerate_followup_endpoint(request: Request, followup_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    enforce_rate_limit(request, "followup_regen", 12, 60, user_key=user.id)
    res = regenerate_followup_draft(
        request.app.state.settings,
        request.app.state.secret_box,
        request.app.state.session_factory,
        user.id,
        followup_id,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=int(res.get("status_code", 400)), detail=res.get("error", "Failed to regenerate draft."))
    return res


@router.post("/followups/{followup_id}/dismiss")
def dismiss_followup_endpoint(request: Request, followup_id: str):
    user, _ = require_user(request)
    verify_csrf(request)
    res = mark_followup_not_needed(
        request.app.state.settings,
        request.app.state.secret_box,
        request.app.state.session_factory,
        user.id,
        followup_id,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=int(res.get("status_code", 404)), detail=res.get("error", "Follow-up draft not found."))
    return res
