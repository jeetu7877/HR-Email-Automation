"""Dedicated platform transactional mailer for verification, reset & welcome emails ONLY.

Supports (in priority order):
1. Brevo HTTP API (`BREVO_API_KEY` + `SMTP_FROM_EMAIL`) — HTTPS port 443, works on Render Free!
2. Resend HTTP API (`RESEND_API_KEY` + `SMTP_FROM_EMAIL`) — HTTPS port 443, works on Render Free!
3. SMTP (`SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_APP_PASSWORD`) — note Render Free blocks outbound SMTP ports 25/465/587.

Never uses or shares any user's Gmail OAuth token.
"""

from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

import httpx

from saas.config import Settings

logger = logging.getLogger(__name__)


def _send_via_brevo(settings: Settings, to_email: str, subject: str, text_body: str, html_body: str) -> tuple[bool, str]:
    sender_email = settings.smtp_from_email
    if not sender_email:
        logger.error("Brevo configured but SMTP_FROM_EMAIL is empty.")
        return False, "brevo_missing_sender_email"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": settings.brevo_api_key, "Content-Type": "application/json"},
                json={
                    "sender": {"name": settings.smtp_from_name, "email": sender_email},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": text_body,
                    "htmlContent": html_body,
                },
            )
        if resp.status_code in (200, 201, 202):
            msg_id = ""
            try:
                msg_id = str((resp.json() or {}).get("messageId", "") or "").strip()[:150]
            except Exception:
                msg_id = ""
            # Note: HTTP 201 means Brevo ACCEPTED the message for relay — not guaranteed inbox delivery yet.
            return True, f"accepted_brevo:{msg_id}" if msg_id else "accepted_brevo"
        err_code = f"brevo_http_{resp.status_code}"
        if resp.status_code in (401, 403):
            err_code = f"brevo_auth_error_{resp.status_code}"
        elif resp.status_code == 400 and "sender" in (resp.text or "").lower():
            err_code = "brevo_sender_unverified"
        logger.error("Brevo API rejected email (HTTP %s, code=%s): %s", resp.status_code, err_code, resp.text[:300])
        return False, err_code
    except Exception as exc:
        logger.error("Brevo API exception: %s", type(exc).__name__)
        return False, f"brevo_network_error:{type(exc).__name__}"


def _send_via_resend(settings: Settings, to_email: str, subject: str, text_body: str, html_body: str) -> tuple[bool, str]:
    sender = f"{settings.smtp_from_name} <{settings.smtp_from_email or 'onboarding@resend.dev'}>"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"},
                json={
                    "from": sender,
                    "to": [to_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
            )
        if resp.status_code in (200, 201):
            return True, "sent_resend"
        logger.error("Resend API error HTTP %s: %s", resp.status_code, resp.text[:300])
        return False, f"resend_http_{resp.status_code}"
    except Exception as exc:
        logger.error("Resend API exception: %s", exc)
        return False, str(exc)


def send_platform_email(
    settings: Settings,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> tuple[bool, str]:
    """Send transactional auth email via Brevo HTTPS API, Resend HTTPS API, or SMTP."""
    if settings.brevo_api_key:
        return _send_via_brevo(settings, to_email, subject, text_body, html_body)
    if settings.resend_api_key:
        return _send_via_resend(settings, to_email, subject, text_body, html_body)
    if not (settings.smtp_host and settings.smtp_user and settings.smtp_app_password):
        logger.warning(
            "No platform email provider configured (set BREVO_API_KEY + SMTP_FROM_EMAIL, "
            "RESEND_API_KEY, or SMTP_HOST/SMTP_USER/SMTP_APP_PASSWORD). "
            "Skipped transactional email to %s with subject '%s'.",
            to_email,
            subject,
        )
        return False, "email_provider_not_configured"

    msg = EmailMessage()
    msg["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_email))
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        context = ssl.create_default_context()
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=15) as server:
                server.login(settings.smtp_user, settings.smtp_app_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(settings.smtp_user, settings.smtp_app_password)
                server.send_message(msg)
        return True, "sent"
    except Exception as exc:
        logger.error("Transactional SMTP send failed: %s", exc)
        return False, str(exc)


def _auth_email_shell(settings: Settings, heading: str, body_html: str, cta_label: str, cta_url: str, note: str) -> str:
    safe_url = html.escape(cta_url, quote=True)
    return f"""
    <!doctype html>
    <html><body style="margin:0;padding:24px;background:#F6F7FC;font-family:Inter,Arial,sans-serif;color:#111827;">
      <div style="max-width:520px;margin:0 auto;background:#FFFFFF;border:1px solid #E5E7EB;border-radius:16px;overflow:hidden;">
        <div style="background:linear-gradient(135deg,#003B3B 0%,#079B91 55%,#5638F5 100%);padding:22px 26px;color:#FFFFFF;">
          <div style="font-size:18px;font-weight:800;letter-spacing:-0.02em;">{html.escape(settings.app_name)}</div>
          <div style="font-size:12px;opacity:0.9;margin-top:2px;">Career Outreach SaaS</div>
        </div>
        <div style="padding:26px;">
          <h2 style="margin:0 0 12px 0;font-size:19px;color:#111827;">{html.escape(heading)}</h2>
          <div style="font-size:14px;line-height:1.6;color:#334155;">{body_html}</div>
          <div style="margin:24px 0;">
            <a href="{safe_url}" style="display:inline-block;background:#5638F5;color:#FFFFFF;text-decoration:none;
              padding:12px 22px;border-radius:10px;font-weight:600;font-size:14px;">{html.escape(cta_label)}</a>
          </div>
          <p style="font-size:12px;color:#64748B;line-height:1.5;word-break:break-all;">
            Or open this link directly:<br><a href="{safe_url}" style="color:#5638F5;">{safe_url}</a>
          </p>
          <p style="font-size:12px;color:#94A3B8;margin-top:20px;border-top:1px solid #E5E7EB;padding-top:14px;">{html.escape(note)}</p>
        </div>
      </div>
    </body></html>
    """


def send_verification_email(
    settings: Settings,
    to_email: str,
    name: str,
    verify_url: str,
    otp_code: str = "",
) -> tuple[bool, str]:
    greeting = f"Hi {html.escape(name)}," if name else "Hi there,"
    otp_text = f"\nYour 6-digit verification code (expires in 15 minutes): {otp_code}\n" if otp_code else ""
    otp_html = (
        f'<div style="margin:18px 0;padding:14px 18px;border:1px dashed #6366F1;border-radius:10px;background:#EEF2FF;text-align:center;">'
        f'<div style="font-size:11px;color:#4338CA;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;">Verification Code (15 min)</div>'
        f'<div style="font-size:28px;font-weight:800;letter-spacing:0.25em;color:#0F172A;margin-top:4px;">{html.escape(otp_code)}</div>'
        f'</div>'
        if otp_code
        else ""
    )
    text_body = (
        f"Welcome to {settings.app_name}!\n"
        f"\nVerify your email address by clicking this link (expires in 30 minutes):\n{verify_url}\n"
        f"{otp_text}\n"
        "If you did not create an account, you can safely ignore this email."
    )
    html_body = _auth_email_shell(
        settings,
        heading="Verify Your Email Address",
        body_html=(
            f"<p>{greeting}</p>"
            f"<p>Welcome to <strong>{html.escape(settings.app_name)}</strong>! Please confirm your email address by clicking the <strong>Verify Email Address</strong> button below so you can sign in and access your private outreach workspace.</p>"
            f"{otp_html}"
        ),
        cta_label="Verify Email Address",
        cta_url=verify_url,
        note="This verification link expires in 30 minutes and can only be used once. If you didn't create an account, safely ignore this message.",
    )
    return send_platform_email(settings, to_email, "Verify Your HR Connect AI Account", text_body, html_body)


def send_welcome_email(settings: Settings, to_email: str, name: str) -> tuple[bool, str]:
    greeting = f"Hi {html.escape(name)}," if name else "Hi there,"
    dash_url = f"{settings.app_base_url}/dashboard"
    text_body = (
        f"Welcome to {settings.app_name}!\n\n"
        "Your email is verified and your private outreach workspace is ready.\n"
        f"Get started here: {dash_url}\n"
    )
    html_body = _auth_email_shell(
        settings,
        heading=f"Welcome to {settings.app_name}!",
        body_html=(
            f"<p>{greeting}</p>"
            "<p>Your email address is now verified. Your private workspace, encrypted resume vault, "
            "and personal Gmail OAuth integration are ready.</p>"
        ),
        cta_label="Open Dashboard",
        cta_url=dash_url,
        note="You're receiving this because you verified your account on HR Connect AI.",
    )
    return send_platform_email(settings, to_email, f"Welcome to {settings.app_name}!", text_body, html_body)


def send_password_reset_email(settings: Settings, to_email: str, reset_url: str) -> tuple[bool, str]:
    text_body = (
        f"We received a password reset request for your {settings.app_name} account.\n\n"
        f"Reset your password here:\n{reset_url}\n\n"
        "This link expires in 1 hour. If you did not request this, no action is needed."
    )
    html_body = _auth_email_shell(
        settings,
        heading="Reset your password",
        body_html="<p>Click the button below to set a new password for your account.</p>",
        cta_label="Reset Password",
        cta_url=reset_url,
        note="This link expires in 1 hour. If you didn't request a password reset, you can safely ignore this email.",
    )
    return send_platform_email(settings, to_email, f"Reset your {settings.app_name} password", text_body, html_body)
