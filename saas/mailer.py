"""Dedicated platform Gmail SMTP mailer for account verification & password reset ONLY.

Never uses or shares any user's Gmail OAuth token.
"""

from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from saas.config import Settings

logger = logging.getLogger(__name__)


def send_platform_email(
    settings: Settings,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> tuple[bool, str]:
    """Send transactional auth email via dedicated platform SMTP credentials."""
    if not settings.smtp_configured:
        logger.warning(
            "Platform SMTP not configured (set SMTP_HOST/SMTP_USER/SMTP_APP_PASSWORD). "
            "Skipped transactional email to %s with subject '%s'.",
            to_email,
            subject,
        )
        return False, "smtp_not_configured"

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


def send_verification_email(settings: Settings, to_email: str, name: str, verify_url: str) -> tuple[bool, str]:
    greeting = f"Hi {html.escape(name)}," if name else "Hi there,"
    text_body = (
        f"Welcome to {settings.app_name}!\n\n"
        f"Please verify your email address by visiting:\n{verify_url}\n\n"
        "This link expires in 24 hours. If you did not sign up, you can ignore this email."
    )
    html_body = _auth_email_shell(
        settings,
        heading="Verify your email address",
        body_html=f"<p>{greeting}</p><p>Thanks for joining {html.escape(settings.app_name)}. Confirm your email to unlock your personal outreach workspace.</p>",
        cta_label="Verify Email",
        cta_url=verify_url,
        note="This link expires in 24 hours. If you didn't create an account, safely ignore this message.",
    )
    return send_platform_email(settings, to_email, f"Verify your {settings.app_name} email", text_body, html_body)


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
