"""Reference-matched Dashboard for HR Connect AI (real SQLite + real OAuth only)."""

from __future__ import annotations

import datetime
import html

import streamlit as st

from config import AppConfig, update_env_values
from database import EmailDatabase, validate_email_address, validate_profile_url
from email_sender import build_personalized_body, render_body_to_safe_html, send_single_email
from gmail_auth import (
    GmailAuthError,
    authenticate_with_oauth,
    disconnect_gmail,
    get_auth_status,
    get_gmail_service,
)
from resume_manager import list_all_available_resumes, resolve_contact_resume
from ui.components import (
    initials_from_name,
    render_empty_state,
    render_wave_kpi_card,
    render_welcome_banner,
)
from ui.theme import COLORS, gmail_logo_svg, icon_svg


def _token_mtime_label(token_path) -> str:
    try:
        if token_path.exists():
            dt = datetime.datetime.fromtimestamp(token_path.stat().st_mtime)
            return dt.strftime("%d %b, %I:%M %p")
    except OSError:
        pass
    return ""


def _compute_profile_completion(config: AppConfig) -> tuple[int, list[tuple[str, bool]]]:
    li_ok, _ = validate_profile_url(config.linkedin_url, ("linkedin.com",))
    gh_ok, _ = validate_profile_url(config.github_url, ("github.com",))
    lc_ok, _ = validate_profile_url(config.leetcode_url, ("leetcode.com",))

    # Real weighted completion across core profile fields saved in .env
    optional_checks = [
        bool(config.sender_name.strip()),
        bool(config.sender_institution.strip()),
        bool(config.sender_phone.strip()),
        bool(config.sender_degree.strip()),
        bool(config.sender_branch.strip()),
        bool(config.sender_skills.strip()),
    ]
    total_points = 3 + len(optional_checks)
    earned_points = int(li_ok) + int(gh_ok) + int(lc_ok) + sum(int(x) for x in optional_checks)
    pct = int(round((earned_points / max(1, total_points)) * 100))
    return pct, [
        ("LinkedIn URL", li_ok),
        ("GitHub URL", gh_ok),
        ("LeetCode URL", lc_ok),
    ]


def render_dashboard_page(config: AppConfig, db: EmailDatabase) -> None:
    auth = get_auth_status(config.credentials_path, config.token_path)
    metrics = db.get_dashboard_metrics()
    first_name = (config.sender_name or "Jeetu").strip().split()[0]

    pending_approval = len(
        [c for c in db.get_contacts(statuses=["Pending", "Draft"]) if not c["approved"]]
    )

    # 1. Welcome Banner
    render_welcome_banner(first_name=first_name, institution=config.sender_institution)

    # 2. Four Wave Statistics Cards (4 desktop, 2 tablet, 1 mobile)
    with st.container(key="kpi_row"):
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_wave_kpi_card(
                label="Total HR Contacts",
                value=metrics["total"],
                description=f"{metrics['remaining']} remaining",
                icon_name="users",
                icon_color=COLORS["primary"],
                icon_bg=COLORS["purple_light"],
                wave_color="#A78BFA",
                meta_color=COLORS["success"],
            )
        with k2:
            render_wave_kpi_card(
                label="Emails Sent",
                value=metrics["sent"],
                description=f"{metrics['sent_today']} sent today",
                icon_name="mail-check",
                icon_color=COLORS["blue"],
                icon_bg=COLORS["blue_light"],
                wave_color="#93C5FD",
                meta_color=COLORS["success"],
            )
        with k3:
            render_wave_kpi_card(
                label="Pending Approval",
                value=pending_approval,
                description=f"{metrics['approved_ready']} approved",
                icon_name="clock",
                icon_color=COLORS["success"],
                icon_bg=COLORS["success_bg"],
                wave_color="#FCD34D",
                meta_color="#64748B",
            )
        with k4:
            render_wave_kpi_card(
                label="Failed Emails",
                value=metrics["failed"],
                description="Needs attention" if metrics["failed"] else "Zero errors",
                icon_name="alert-triangle",
                icon_color=COLORS["danger"],
                icon_bg=COLORS["danger_bg"],
                wave_color="#FCA5A5",
                meta_color=COLORS["danger"] if metrics["failed"] else COLORS["success"],
            )

    # 3. Gmail Integration + Profile Completion (2-column row)
    g_col, p_col = st.columns([1.15, 1])

    with g_col:
        with st.container(border=True, key="gmail_integ_card"):
            if auth["authenticated"]:
                token_ts = _token_mtime_label(config.token_path)
                last_line = f"Last connected: {token_ts}" if token_ts else "OAuth 2.0 session active"
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;">
                        <div style="min-width:0;">
                            <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                                {gmail_logo_svg(26)}
                                <div>
                                    <div class="hc-card-title">Gmail Integration</div>
                                    <div class="hc-card-sub" style="margin:0;">Connected and ready to send emails</div>
                                </div>
                            </div>
                            <span class="hc-pill hc-pill-sent" style="margin-bottom:6px;">
                                {icon_svg("check-circle", 12, "#047857")}<span>Connected</span>
                            </span>
                            <div style="font-size:13.5px;font-weight:700;color:#111827;margin-top:4px;">
                                {html.escape(auth['email'] or 'Authorized Gmail Account')}
                            </div>
                            <div style="font-size:11.5px;color:#64748B;margin-top:2px;">{html.escape(last_line)}</div>
                        </div>
                        <div class="hc-big-check">{icon_svg("check-circle", 22, "#16A36A")}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                gb1, gb2, _ = st.columns([1, 1, 0.8])
                if gb1.button("Disconnect", key="dash_gm_disconnect", width="stretch"):
                    disconnect_gmail(config.token_path)
                    st.rerun()
                if gb2.button("Manage", type="primary", key="dash_gm_manage", width="stretch"):
                    st.session_state["active_page"] = "Send Center"
                    st.rerun()
            else:
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;">
                        <div>
                            <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                                {gmail_logo_svg(26)}
                                <div>
                                    <div class="hc-card-title">Gmail Integration</div>
                                    <div class="hc-card-sub" style="margin:0;">Authorize via Google OAuth 2.0 to send emails</div>
                                </div>
                            </div>
                            <span class="hc-pill hc-pill-draft">Not Connected</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if not auth["has_client_file"] and auth.get("is_cloud"):
                    st.info(
                        "Cloud mode: set `GMAIL_TOKEN_JSON` in Render → Environment (from your local `token.json`) "
                        "to connect Gmail safely. Your local desktop data stays safely on your PC."
                    )
                    if st.button("Open Settings", key="dash_gm_manage_off", width="stretch"):
                        st.session_state["active_page"] = "Settings"
                        st.rerun()
                else:
                    gb1, gb2, _ = st.columns([1.2, 1, 0.8])
                    if auth["has_client_file"] and not auth.get("is_cloud"):
                        if gb1.button(
                            "Connect Gmail", type="primary", key="dash_gm_connect", width="stretch"
                        ):
                            try:
                                with st.spinner("Waiting for Google OAuth consent…"):
                                    authenticate_with_oauth(config.credentials_path, config.token_path)
                                st.rerun()
                            except GmailAuthError as exc:
                                st.error(str(exc))
                    if gb2.button("Manage", key="dash_gm_manage_off", width="stretch"):
                        st.session_state["active_page"] = "Send Center"
                        st.rerun()

    with p_col:
        with st.container(border=True, key="profile_comp_card"):
            pct, checks = _compute_profile_completion(config)
            checklist_html = "".join(
                f'<div class="hc-pf-row">'
                f'{icon_svg("check-circle" if ok else "alert-circle", 15, "#16A36A" if ok else "#F59E0B")}'
                f'<span>{html.escape(name)}</span></div>'
                for name, ok in checks
            )
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:9px;margin-bottom:6px;">
                    {icon_svg("user", 19, "#5638F5")}
                    <div>
                        <div class="hc-card-title">Profile Completion</div>
                        <div class="hc-card-sub" style="margin:0;">Complete your profile for better outreach.</div>
                    </div>
                </div>
                <div style="display:flex;align-items:center;gap:10px;margin:10px 0 8px 0;">
                    <div class="hc-progress-track" style="flex:1;">
                        <div class="hc-progress-fill" style="width:{pct}%;"></div>
                    </div>
                    <span style="font-size:12.5px;font-weight:700;color:#111827;">{pct}%</span>
                </div>
                <div style="display:flex;align-items:flex-end;justify-content:space-between;gap:10px;flex-wrap:wrap;">
                    <div>{checklist_html}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            pb_sp, pb_btn = st.columns([1.2, 1])
            if pb_btn.button("Complete Profile →", type="primary", key="dash_complete_pf", width="stretch"):
                st.session_state["active_page"] = "Resume & Profile"
                st.rerun()

    # 4. Horizontal Test Email Verification Card
    test_status = db.get_test_verification_status()
    lib_resumes = list_all_available_resumes(config, db)

    with st.container(border=True, key="test_verify_card"):
        c_info, c_email, c_pdf, c_btn, c_status = st.columns([1.65, 1.65, 1.25, 1.35, 0.85])
        with c_info:
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:10px;">
                    <div style="width:38px;height:38px;border-radius:10px;background:#F0EDFF;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                        {icon_svg("mail-check", 20, "#5638F5")}
                    </div>
                    <div style="min-width:0;">
                        <div class="hc-card-title" style="font-size:14px;">Test Email Verification</div>
                        <div class="hc-card-sub" style="margin:0;font-size:11.5px;">Verify Gmail & PDF attachment before batch sending.</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_email:
            test_to = st.text_input(
                "Test email",
                value=config.test_email_address or auth.get("email", ""),
                placeholder="Enter your email address...",
                label_visibility="collapsed",
                key="dash_test_to",
            )
        with c_pdf:
            pdf_labels = [f"{r['filename']} ({r['file_size'] / 1024:.0f} KB)" for r in lib_resumes]
            if pdf_labels:
                chosen_pdf_lbl = st.selectbox(
                    "Resume PDF", pdf_labels, label_visibility="collapsed", key="dash_test_pdf"
                )
                chosen_resume = lib_resumes[pdf_labels.index(chosen_pdf_lbl)]
            else:
                chosen_resume = None
                st.text_input("Resume", value="No PDF uploaded", disabled=True, label_visibility="collapsed")
        with c_btn:
            can_test = auth["authenticated"] and chosen_resume is not None and bool(test_to.strip())
            if st.button("Send Test Email", type="primary", disabled=not can_test, width="stretch", key="dash_test_send"):
                ok_em, norm_em, err_em = validate_email_address(test_to)
                if not ok_em:
                    st.error(err_em)
                else:
                    try:
                        svc = get_gmail_service(config.credentials_path, config.token_path)
                        t_subj = f"[TEST] {config.default_subject}"
                        t_body = build_personalized_body(
                            company_name="Acme Test Company",
                            sender_name=config.sender_name,
                            sender_institution=config.sender_institution,
                            linkedin_url=config.linkedin_url,
                            github_url=config.github_url,
                            leetcode_url=config.leetcode_url,
                            sender_degree=config.sender_degree,
                            sender_branch=config.sender_branch,
                            sender_graduation_year=config.sender_graduation_year,
                            sender_cgpa=config.sender_cgpa,
                            sender_skills=config.sender_skills,
                            sender_phone=config.sender_phone,
                            sender_email=config.sender_email,
                        )
                        t_html = render_body_to_safe_html(t_body)
                        with st.spinner("Sending test email…"):
                            out = send_single_email(
                                gmail_service=svc,
                                to_email=norm_em,
                                subject=t_subj,
                                body=t_body,
                                body_html=t_html,
                                resume_path=chosen_resume["path"],
                                attachment_filename=chosen_resume["filename"],
                                from_email=auth.get("email", ""),
                                max_retries=config.max_send_retries,
                            )
                        db.mark_send_result(
                            contact_id=None,
                            company_name="Acme Test Company",
                            recipient_email=norm_em,
                            subject=t_subj,
                            body=t_body,
                            body_html=t_html,
                            resume_filename=chosen_resume["filename"],
                            resume_path=chosen_resume["stored_path"],
                            send_mode="test",
                            success=out.success,
                            gmail_message_id=out.message_id,
                            error_message=out.error_message,
                            attempts=out.attempts,
                        )
                        if out.success:
                            db.record_test_send_success(norm_em, out.message_id)
                            update_env_values({"TEST_EMAIL_ADDRESS": norm_em})
                            st.success("Test email sent!")
                            st.rerun()
                        else:
                            st.error(out.error_message)
                    except GmailAuthError as exc:
                        st.error(str(exc))
        with c_status:
            if test_status["verified"]:
                st.markdown(
                    f'<div style="display:flex;justify-content:flex-end;align-items:center;height:36px;">'
                    f'<span class="hc-pill hc-pill-sent">{icon_svg("check-circle", 12, "#047857")}Ready to send!</span></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div style="display:flex;justify-content:flex-end;align-items:center;height:36px;">'
                    '<span class="hc-pill hc-pill-draft">Verify first</span></div>',
                    unsafe_allow_html=True,
                )

    # 5. Approved Email Campaigns Table (Real SQLite Records Only)
    with st.container(border=True, key="campaigns_card"):
        h_left, h_srch, h_flt, h_sel = st.columns([2.2, 1.5, 1, 0.9])
        with h_left:
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:9px;">
                    {icon_svg("list", 18, "#5638F5")}
                    <div>
                        <div class="hc-card-title">Approved Email Campaigns</div>
                        <div class="hc-card-sub" style="margin:0;">Review your approved emails before sending.</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        camp_q = h_srch.text_input(
            "Search approved",
            placeholder="Search company or HR email...",
            label_visibility="collapsed",
            key="dash_camp_search",
        )
        camp_status = h_flt.selectbox(
            "Status filter",
            ["All Status", "Custom Resume", "Default Resume"],
            label_visibility="collapsed",
            key="dash_camp_filter",
        )
        if h_sel.button("✓ Select All", type="primary", width="stretch", key="dash_camp_selall"):
            st.session_state["active_page"] = "Send Center"
            st.rerun()

        approved_rows = [
            c for c in db.get_contacts(approved_only=True) if c["status"] != "Sent"
        ]
        visible_rows = []
        for c in approved_rows:
            if camp_q.strip():
                term = camp_q.strip().lower()
                if term not in c["company_name"].lower() and term not in c["email"].lower():
                    continue
            r_info = resolve_contact_resume(config, db, c)
            if camp_status != "All Status" and r_info["badge"] != camp_status:
                continue
            visible_rows.append((c, r_info))

        if not visible_rows:
            render_empty_state(
                "mail",
                "No approved emails yet",
                "Add HR contacts, personalize drafts in Email Composer, and approve them in Email Preview.",
            )
            e1, e2, _ = st.columns([1, 1, 2.5])
            if e1.button("Add HR Contacts", type="primary", width="stretch", key="dash_empty_add"):
                st.session_state["contacts_initial_tab"] = "add"
                st.session_state["active_page"] = "HR Contacts"
                st.rerun()
            if e2.button("Review Drafts", width="stretch", key="dash_empty_prev"):
                st.session_state["active_page"] = "Email Preview"
                st.rerun()
        else:
            st.markdown(
                """
                <div class="hc-camp-head">
                    <span>Company</span>
                    <span>HR Email</span>
                    <span>Subject</span>
                    <span>Resume Attachment</span>
                    <span>Action</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            for c, r_info in visible_rows[:12]:
                subj_short = (c["subject"] or config.default_subject)
                if len(subj_short) > 40:
                    subj_short = subj_short[:38] + "…"
                size_kb = f"({r_info['size_bytes'] / 1024:.0f} KB)" if r_info["valid"] else ""
                fname = r_info["filename"] or "No PDF"

                rc1, rc2, rc3, rc4, rc5 = st.columns([1.5, 1.6, 2.0, 1.6, 0.9])
                with rc1:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:8px;padding-top:4px;">'
                        f'<span class="hc-co-badge">{html.escape(initials_from_name(c["company_name"]))}</span>'
                        f'<span style="font-size:13px;font-weight:600;color:#111827;">{html.escape(c["company_name"])}</span></div>',
                        unsafe_allow_html=True,
                    )
                with rc2:
                    st.markdown(
                        f'<div style="font-size:12.5px;color:#475569;padding-top:7px;">{html.escape(c["email"])}</div>',
                        unsafe_allow_html=True,
                    )
                with rc3:
                    st.markdown(
                        f'<div style="font-size:12.5px;color:#334155;padding-top:7px;">{html.escape(subj_short)}</div>',
                        unsafe_allow_html=True,
                    )
                with rc4:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:4px;">'
                        f'<span class="hc-pdf-chip">{icon_svg("file-text", 12, "#5638F5")}{html.escape(fname)}</span>'
                        f'<span style="font-size:11px;color:#64748B;">{html.escape(size_kb)}</span>'
                        f'<span class="hc-pill hc-pill-approved" style="padding:2px 7px;font-size:10.5px;">Approved</span></div>',
                        unsafe_allow_html=True,
                    )
                with rc5:
                    ab1, ab2 = st.columns(2)
                    if ab1.button("View", key=f"dv_{c['id']}", width="stretch"):
                        st.session_state["preview_contact_id"] = c["id"]
                        st.session_state["active_page"] = "Email Preview"
                        st.rerun()
                    if ab2.button("Edit", key=f"de_{c['id']}", width="stretch"):
                        st.session_state["composer_selected_ids"] = [c["id"]]
                        st.session_state["preview_contact_id"] = c["id"]
                        st.session_state["active_page"] = "Email Composer"
                        st.rerun()
