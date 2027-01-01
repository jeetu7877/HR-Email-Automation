"""Multi-tenant SQLAlchemy 2.0 schema with strict user_id ownership & encrypted storage."""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_sub: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="user")  # user | owner | admin
    plan: Mapped[str] = mapped_column(String(20), nullable=False, default="free")  # free | pro | owner
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())
    last_login_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    institution: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    degree: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    branch: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    graduation_year: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    cgpa: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    skills: Mapped[str] = mapped_column(Text, nullable=False, default="")
    projects: Mapped[str] = mapped_column(Text, nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    github_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    leetcode_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    signature: Mapped[str] = mapped_column(Text, nullable=False, default="")
    avatar_url: Mapped[str] = mapped_column(String(600), nullable=False, default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class VerificationToken(Base):
    __tablename__ = "verification_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)  # verify_email | reset_password
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    plan_code: Mapped[str] = mapped_column(String(20), nullable=False, default="free")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    ai_used_today: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_usage_date: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class UserSetting(Base):
    __tablename__ = "user_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    default_subject: Mapped[str] = mapped_column(String(300), nullable=False, default="Application for Software Engineering Internship")
    daily_send_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    batch_send_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    send_delay_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    max_send_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    test_email_address: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    test_verified_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notify_on_batch_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_on_failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    followup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    followup_delay_days: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    default_resume_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class GmailConnection(Base):
    __tablename__ = "gmail_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    gmail_email: Mapped[str] = mapped_column(String(320), nullable=False)
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scopes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    token_expiry: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_history_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    last_synced_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    connected_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ResumeFile(Base):
    __tablename__ = "resume_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False, default="Resume")
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="General")
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(24), nullable=False, default="postgres_enc")  # postgres_enc | s3
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    encrypted_content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uploaded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class HRContact(Base):
    __tablename__ = "hr_contacts"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_email", name="uq_hr_contacts_user_email"),
        Index("ix_hr_contacts_user_status", "user_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    hr_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    hr_email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    designation: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    company_website: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    company_domain: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    job_role: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    job_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resume_files.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="Pending")  # Pending | Draft | Approved | Sending | Sent | Failed | Opted Out
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_contacted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EmailTemplate(Base):
    __tablename__ = "email_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EmailDraft(Base):
    __tablename__ = "email_drafts"
    __table_args__ = (
        UniqueConstraint("user_id", "contact_id", name="uq_email_drafts_user_contact"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str] = mapped_column(ForeignKey("hr_contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resume_files.id", ondelete="SET NULL"), nullable=True)
    personalization_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft")  # Draft | Generated | Edited | Approved
    generation_source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    personalization_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class EmailCampaign(Base):
    __tablename__ = "email_campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")  # all_unsent | manual | retry
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # pending | running | completed | stopped
    total_selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eligible_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailSendHistory(Base):
    __tablename__ = "email_send_history"
    __table_args__ = (
        Index("ix_send_history_user_status_time", "user_id", "status", "sent_at"),
        Index("ix_send_history_user_norm_email", "user_id", "normalized_email"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("hr_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("email_campaigns.id", ondelete="SET NULL"), nullable=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    sender_gmail: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resume_files.id", ondelete="SET NULL"), nullable=True)
    send_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="live")  # live | test
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # Sent | Failed | Blocked
    gmail_message_id: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    gmail_thread_id: Mapped[str] = mapped_column(String(160), nullable=False, default="", index=True)
    rfc_message_id: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sent_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    otp_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    provider_message_id: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    otp_expires_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    max_contacts: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    daily_email_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    max_resumes: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    price_label: Mapped[str] = mapped_column(String(40), nullable=False, default="$0 / month")


class UserUsage(Base):
    __tablename__ = "user_usage"
    __table_args__ = (UniqueConstraint("user_id", "usage_date", name="uq_user_usage_day"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    usage_date: Mapped[str] = mapped_column(String(16), nullable=False)
    emails_sent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_generations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name", name="uq_companies_user_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    domain: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class GmailThread(Base):
    __tablename__ = "gmail_threads"
    __table_args__ = (UniqueConstraint("user_id", "gmail_thread_id", name="uq_gmail_threads_user_tid"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("hr_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    sent_history_id: Mapped[str | None] = mapped_column(ForeignKey("email_send_history.id", ondelete="SET NULL"), nullable=True)
    gmail_thread_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    last_message_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class HRReply(Base):
    __tablename__ = "hr_replies"
    __table_args__ = (
        UniqueConstraint("user_id", "gmail_message_id", name="uq_hr_replies_user_msgid"),
        Index("ix_hr_replies_user_read_cat", "user_id", "is_read", "category"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("hr_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    sent_history_id: Mapped[str | None] = mapped_column(ForeignKey("email_send_history.id", ondelete="SET NULL"), nullable=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    hr_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    hr_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    gmail_message_id: Mapped[str] = mapped_column(String(160), nullable=False)
    gmail_thread_id: Mapped[str] = mapped_column(String(160), nullable=False, default="", index=True)
    in_reply_to: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    references_header: Mapped[str] = mapped_column(Text, nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(350), nullable=False, default="")
    reply_body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    original_subject: Mapped[str] = mapped_column(String(350), nullable=False, default="")
    original_body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="Other")  # Interested | Interview Scheduled | Resume Requested | Rejected | Other
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    matched_by: Mapped[str] = mapped_column(String(30), nullable=False, default="sender_email")  # thread_id | in_reply_to | references | sender_email
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    received_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReplyClassification(Base):
    __tablename__ = "reply_classifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reply_id: Mapped[str] = mapped_column(ForeignKey("hr_replies.id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="rule_based")  # gemini_ai | rule_based
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EmailSyncHistory(Base):
    __tablename__ = "email_sync_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    sync_type: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")  # manual | background
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="success")  # success | error | skipped
    messages_checked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    replies_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FollowUpDraft(Base):
    """Automated Gmail Draft follow-up tracking per (user_id, sent_history_id, cycle_number).

    NEVER sends automatically — drafts are created strictly inside the user's Gmail Drafts folder.
    """

    __tablename__ = "follow_up_drafts"
    __table_args__ = (
        UniqueConstraint("user_id", "sent_history_id", "cycle_number", name="uq_followup_user_sent_cycle"),
        Index("ix_followup_user_status", "user_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    sent_history_id: Mapped[str] = mapped_column(ForeignKey("email_send_history.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("hr_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    hr_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    hr_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    job_role: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    cycle_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    original_sent_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    original_subject: Mapped[str] = mapped_column(String(350), nullable=False, default="")
    gmail_thread_id: Mapped[str] = mapped_column(String(160), nullable=False, default="", index=True)
    original_rfc_message_id: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(350), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    gmail_draft_id: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    gmail_draft_message_id: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    generation_source: Mapped[str] = mapped_column(String(40), nullable=False, default="gemini_ai")  # gemini_ai | rule_based
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft_created")  # draft_created | cancelled_replied | not_needed | error
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
