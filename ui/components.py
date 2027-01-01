"""Reusable reference-matched SaaS components for HR Connect AI."""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Optional

import streamlit as st

from email_sender import render_body_to_safe_html, validate_resume_pdf
from ui.theme import gmail_logo_svg, icon_svg


def initials_from_name(name: str) -> str:
    parts = [p for p in (name or "").strip().split() if p]
    if not parts:
        return "HR"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def status_badge_html(status: str, approved: bool = False) -> str:
    if approved and status != "Sent":
        return '<span class="hc-pill hc-pill-approved">Approved</span>'
    mapping = {
        "Sent": "hc-pill-sent",
        "Pending": "hc-pill-pending",
        "Draft": "hc-pill-draft",
        "Failed": "hc-pill-failed",
    }
    cls = mapping.get(status, "hc-pill-pending")
    return f'<span class="hc-pill {cls}">{html.escape(status or "Pending")}</span>'


def resume_badge_html(badge: str) -> str:
    mapping = {
        "Custom Resume": "hc-pill-custom",
        "Default Resume": "hc-pill-default",
        "No Resume": "hc-pill-none",
    }
    cls = mapping.get(badge, "hc-pill-none")
    return f'<span class="hc-pill {cls}">{html.escape(badge or "No Resume")}</span>'


def render_top_navbar(config, db, auth: dict) -> None:
    """Compact top navigation bar: global search left, Gmail pill + bell + avatar right."""
    metrics = db.get_dashboard_metrics()
    alert_count = metrics["failed"]
    initial = (config.sender_name or "J").strip()[0].upper()

    c_search, c_right = st.columns([2.2, 1.35])
    with c_search:
        query = st.text_input(
            "Global Search",
            placeholder="Search companies, emails... (Ctrl + K)",
            label_visibility="collapsed",
            key="global_search_input",
        )
        if query and query.strip() != st.session_state.get("_last_global_q", ""):
            st.session_state["_last_global_q"] = query.strip()
            st.session_state["crm_search"] = query.strip()
            if st.session_state.get("active_page") != "HR Contacts":
                st.session_state["active_page"] = "HR Contacts"
                st.rerun()

    with c_right:
        if auth.get("authenticated"):
            pill_html = (
                f'<span class="hc-top-pill">{gmail_logo_svg(15)}'
                '<span>Gmail Connected</span><span class="hc-dot hc-dot-green"></span></span>'
            )
        else:
            pill_html = (
                f'<span class="hc-top-pill hc-top-pill-warn">{gmail_logo_svg(15)}'
                '<span>Connect Gmail</span></span>'
            )
        badge_html = (
            f'<span class="hc-bell-badge">{alert_count}</span>' if alert_count > 0 else ""
        )
        st.markdown(
            f"""
            <div class="hc-topbar-right">
                {pill_html}
                <div class="hc-top-bell">{icon_svg("bell", 15, "#475569")}{badge_html}</div>
                <div class="hc-top-avatar">{html.escape(initial)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_page_header(
    title: str, subtitle: str, right_badge_html: str = ""
) -> None:
    st.markdown(
        f"""
        <div class="hc-header">
            <div>
                <h1 class="hc-title">{html.escape(title)}</h1>
                <p class="hc-subtitle">{html.escape(subtitle)}</p>
            </div>
            <div>{right_badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_connection_badge(auth: dict) -> str:
    if auth.get("authenticated"):
        email = html.escape(auth.get("email") or "Gmail Connected")
        return (
            f'<span class="hc-pill hc-pill-sent">{gmail_logo_svg(14)}'
            f'<span>{email}</span><span class="hc-dot hc-dot-green"></span></span>'
        )
    if auth.get("has_client_file"):
        return '<span class="hc-pill hc-pill-draft"><span class="hc-dot hc-dot-amber"></span>Not Connected</span>'
    return '<span class="hc-pill hc-pill-failed"><span class="hc-dot hc-dot-red"></span>OAuth Missing</span>'


def render_wave_kpi_card(
    label: str,
    value: int | str,
    description: str,
    icon_name: str,
    icon_color: str,
    icon_bg: str,
    wave_color: str,
    meta_color: str = "#16A36A",
) -> None:
    """Reference-matched KPI card with circular icon and subtle bottom-right wave SVG."""
    st.markdown(
        f"""
        <div class="hc-wave-kpi">
            <div class="hc-wave-icon" style="background:{icon_bg};">
                {icon_svg(icon_name, 22, icon_color)}
            </div>
            <div class="hc-wave-body">
                <div class="hc-wave-val">{html.escape(str(value))}</div>
                <div class="hc-wave-label">{html.escape(label)}</div>
                <div class="hc-wave-meta" style="color:{meta_color};">{html.escape(description)}</div>
            </div>
            <svg class="hc-wave-svg" viewBox="0 0 120 64" fill="none" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">
                <path d="M0 54 C24 38, 42 58, 66 36 C86 18, 102 26, 120 8 L120 64 L0 64 Z" fill="{wave_color}" fill-opacity="0.24"/>
                <path d="M18 64 C40 44, 58 60, 82 40 C98 27, 110 32, 120 20 L120 64 Z" fill="{wave_color}" fill-opacity="0.32"/>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str | int,
    description: str,
    icon_name: str,
    icon_color: str,
    icon_bg: str,
    dot_color: str = "",
) -> None:
    dot = (
        f'<span class="hc-dot" style="background:{dot_color};width:6px;height:6px;"></span>'
        if dot_color
        else ""
    )
    st.markdown(
        f"""
        <div class="hc-kpi">
            <div class="hc-kpi-top">
                <span class="hc-kpi-label">{html.escape(label)}</span>
                <div class="hc-kpi-icon" style="background:{icon_bg};">{icon_svg(icon_name, 16, icon_color)}</div>
            </div>
            <div class="hc-kpi-value">{html.escape(str(value))}</div>
            <div class="hc-kpi-desc">{dot}<span>{html.escape(description)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_welcome_banner(first_name: str, institution: str) -> None:
    """Light lavender welcome banner with paper plane path & clean architectural campus vector."""
    st.markdown(
        f"""
        <div class="hc-welcome">
            <div style="min-width:0;">
                <div class="hc-welcome-title">Welcome back, {html.escape(first_name)}</div>
                <div class="hc-welcome-sub">Manage your HR outreach and internship applications from one place.</div>
            </div>
            <div class="hc-welcome-art">
                <svg width="110" height="66" viewBox="0 0 110 66" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M4 58 C24 62, 40 36, 62 42 C74 45, 82 32, 88 22" stroke="#7657FF" stroke-width="1.6" stroke-dasharray="4 4" stroke-linecap="round"/>
                    <path d="M74 20 L106 8 L94 34 L86 24 L74 20 Z" fill="#5638F5"/>
                    <path d="M86 24 L106 8 L80 22 L86 24 Z" fill="#8B75FF"/>
                    <path d="M86 24 L84 32 L90 27" fill="#4338CA"/>
                </svg>
                <svg width="186" height="66" viewBox="0 0 186 66" fill="none" xmlns="http://www.w3.org/2000/svg" style="border-radius:10px;">
                    <rect x="0" y="0" width="186" height="66" rx="10" fill="#DDE6FA" fill-opacity="0.65"/>
                    <rect x="18" y="30" width="150" height="36" rx="2" fill="#FFFFFF" fill-opacity="0.92"/>
                    <rect x="52" y="18" width="82" height="48" rx="2" fill="#F8FAFC"/>
                    <rect x="52" y="18" width="82" height="6" fill="#C7D2FE"/>
                    <rect x="18" y="30" width="34" height="5" fill="#CBD5E1"/>
                    <rect x="134" y="30" width="34" height="5" fill="#CBD5E1"/>
                    <rect x="64" y="30" width="10" height="10" rx="1" fill="#A5B4FC"/>
                    <rect x="80" y="30" width="10" height="10" rx="1" fill="#A5B4FC"/>
                    <rect x="96" y="30" width="10" height="10" rx="1" fill="#A5B4FC"/>
                    <rect x="112" y="30" width="10" height="10" rx="1" fill="#A5B4FC"/>
                    <rect x="84" y="47" width="18" height="19" rx="2" fill="#6366F1" fill-opacity="0.55"/>
                    <rect x="26" y="40" width="8" height="8" rx="1" fill="#CBD5E1"/>
                    <rect x="38" y="40" width="8" height="8" rx="1" fill="#CBD5E1"/>
                    <rect x="140" y="40" width="8" height="8" rx="1" fill="#CBD5E1"/>
                    <rect x="152" y="40" width="8" height="8" rx="1" fill="#CBD5E1"/>
                    <circle cx="14" cy="52" r="10" fill="#86EFAC" fill-opacity="0.7"/>
                    <circle cx="174" cy="50" r="11" fill="#6EE7B7" fill-opacity="0.75"/>
                    <rect x="0" y="61" width="186" height="5" fill="#A7F3D0" fill-opacity="0.6"/>
                    <text x="93" y="13" text-anchor="middle" font-size="8" font-weight="600" fill="#475569" font-family="Inter, sans-serif">{html.escape(institution)}</text>
                </svg>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(icon_name: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hc-empty">
            {icon_svg(icon_name, 22, "#94A3B8")}
            <div class="hc-empty-title">{html.escape(title)}</div>
            <p class="hc-empty-sub">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_gmail_preview_card(
    subject: str,
    sender_name: str,
    sender_email: str,
    recipient_company: str,
    recipient_email: str,
    body_text: str,
    body_html: str = "",
    resume_path: Optional[Path] = None,
    resume_filename_override: str = "",
    resume_badge: str = "",
    status_label: str = "",
    approved: bool = False,
    sent_at: str = "",
) -> None:
    safe_subject = html.escape(subject or "(No subject)")
    safe_sender = html.escape(sender_name or "Jeetu Yadav")
    safe_sender_email = html.escape(sender_email or "Not connected yet")
    safe_company = html.escape(recipient_company or "Recipient Company")
    safe_to = html.escape(recipient_email or "")
    avatar = initials_from_name(sender_name)

    badge = status_badge_html(status_label, approved=approved) if status_label else ""
    date_html = (
        f'<span style="font-size:12px;color:#64748B;">{html.escape(sent_at)}</span>'
        if sent_at
        else '<span style="font-size:12px;color:#64748B;">Individual email · No CC/BCC</span>'
    )
    rendered_body = body_html.strip() if body_html.strip() else render_body_to_safe_html(body_text)
    r_badge_html = resume_badge_html(resume_badge) if resume_badge else ""

    if resume_path and resume_path.exists():
        ok_pdf, _, size_bytes, digest = validate_resume_pdf(resume_path)
        display_name = resume_filename_override or resume_path.name
        meta = f"PDF · {size_bytes / 1024:.1f} KB · SHA-256 {digest}" if ok_pdf else "Invalid PDF"
        attachment_html = f"""
        <div class="hc-mail-attachment">
            <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                <div class="hc-pdf-badge">PDF</div>
                <div style="min-width:0;">
                    <div style="font-size:12.5px;font-weight:600;color:#111827;">{html.escape(display_name)}</div>
                    <div style="font-size:11.5px;color:#64748B;">{html.escape(meta)}</div>
                </div>
            </div>
            <div>{r_badge_html}</div>
        </div>
        """
    elif resume_filename_override:
        attachment_html = f"""
        <div class="hc-mail-attachment">
            <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                <div class="hc-pdf-badge">PDF</div>
                <div style="min-width:0;">
                    <div style="font-size:12.5px;font-weight:600;color:#111827;">{html.escape(resume_filename_override)}</div>
                    <div style="font-size:11.5px;color:#64748B;">Recorded PDF attachment filename</div>
                </div>
            </div>
            <div>{r_badge_html}</div>
        </div>
        """
    else:
        attachment_html = f"""
        <div class="hc-mail-attachment" style="background:#FFFBEB;border-color:#FDE68A;">
            <div style="display:flex;align-items:center;gap:10px;">
                <div class="hc-pdf-badge" style="background:#FEF3C7;color:#B45309;border-color:#FDE68A;">!</div>
                <div>
                    <div style="font-size:12.5px;font-weight:600;color:#92400E;">No resume PDF attached</div>
                    <div style="font-size:11.5px;color:#B45309;">Upload a PDF in Resume Library or assign one to this contact.</div>
                </div>
            </div>
            <div>{resume_badge_html("No Resume")}</div>
        </div>
        """

    st.markdown(
        f"""
        <div class="hc-mail-shell">
            <div class="hc-mail-header">
                <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                    <div class="hc-mail-subject">{safe_subject}</div>
                    {badge}
                </div>
                <div class="hc-mail-meta-row">
                    <div class="hc-mail-sender">
                        <div class="hc-mail-avatar">{avatar}</div>
                        <div>
                            <div style="font-size:13px;font-weight:600;color:#111827;">
                                {safe_sender}
                                <span style="font-weight:400;color:#64748B;">&lt;{safe_sender_email}&gt;</span>
                            </div>
                            <div style="font-size:12px;color:#64748B;">
                                To: <strong style="color:#334155;">{safe_company}</strong> &lt;{safe_to}&gt;
                            </div>
                        </div>
                    </div>
                    <div>{date_html}</div>
                </div>
            </div>
            <div class="hc-mail-body">{rendered_body}</div>
            {attachment_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pdf_preview(pdf_path: Path, height: int = 440) -> None:
    ok_pdf, err_pdf, size_bytes, _ = validate_resume_pdf(pdf_path)
    if not ok_pdf:
        st.error(err_pdf)
        return
    b64 = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
    st.markdown(
        f"""
        <div style="border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;background:#F8F9FD;">
            <iframe src="data:application/pdf;base64,{b64}" width="100%" height="{height}"
                style="border:none;display:block;" title="Resume PDF Preview"></iframe>
        </div>
        <div style="font-size:11.5px;color:#64748B;margin-top:5px;">
            Previewing <strong>{html.escape(pdf_path.name)}</strong> ({size_bytes / 1024:.1f} KB).
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_active_resume_path(config) -> Optional[Path]:
    resumes_dir = Path(config.resumes_dir)
    if not resumes_dir.exists():
        return None
    pdfs = sorted(
        [p for p in resumes_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda p: p.name.lower(),
    )
    if not pdfs:
        return None
    preferred = resumes_dir / config.default_resume_filename
    return preferred if preferred in pdfs else pdfs[0]


def list_resume_pdfs(config) -> list[Path]:
    resumes_dir = Path(config.resumes_dir)
    if not resumes_dir.exists():
        return []
    return sorted(
        [p for p in resumes_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda p: p.name.lower(),
    )
