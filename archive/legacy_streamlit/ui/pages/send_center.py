"""Smart Bulk Email Send Center with permanent SQLite duplicate-locking."""

from __future__ import annotations

import datetime
import html
import time

import pandas as pd
import streamlit as st

from config import AppConfig, update_env_values
from database import EmailDatabase, validate_email_address, validate_profile_url
from email_sender import (
    build_personalized_body,
    render_body_to_safe_html,
    send_single_email,
    validate_sender_profile,
)
from gmail_auth import (
    GmailAuthError,
    authenticate_with_oauth,
    disconnect_gmail,
    get_auth_status,
    get_gmail_service,
)
from resume_manager import (
    classify_contacts_for_sending,
    get_default_resume_info,
    list_all_available_resumes,
    resolve_strict_contact_pdf,
    save_contact_custom_resume,
)
from ui.components import (
    render_connection_badge,
    render_empty_state,
    render_gmail_preview_card,
    render_kpi_card,
    render_page_header,
    render_pdf_preview,
)
from ui.theme import COLORS, gmail_logo_svg, icon_svg


def _init_send_job() -> dict:
    if "send_job" not in st.session_state:
        st.session_state["send_job"] = {
            "status": "idle",
            "campaign_id": None,
            "queue_ids": [],
            "index": 0,
            "sent": 0,
            "failed": 0,
            "skipped": 0,
            "current_company": "",
            "delay_seconds": 8,
            "max_retries": 2,
            "last_message": "",
            "results": [],
        }
    return st.session_state["send_job"]


def _token_last_updated_label(token_path) -> str:
    try:
        if token_path.exists():
            return datetime.datetime.fromtimestamp(token_path.stat().st_mtime).strftime("%d %b %Y, %H:%M")
    except OSError:
        pass
    return ""


def _effective_subject_body(config: AppConfig, db: EmailDatabase, contact: dict) -> tuple[str, str, str]:
    tpl = db.get_default_template()
    subject = contact["subject"] or (tpl["subject"] if tpl else config.default_subject)
    body = contact["body"] or build_personalized_body(
        company_name=contact["company_name"],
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
        template_body=tpl["body"] if tpl else "",
    )
    body_html = contact.get("body_html") or render_body_to_safe_html(body)
    return subject, body, body_html


@st.dialog("Bulk Email Confirmation")
def _bulk_confirmation_dialog(
    mode: str,
    total_selected: int,
    eligible_contacts: list[dict],
    already_sent_count: int,
    missing_pdf_count: int,
    delay_seconds: int,
    config: AppConfig,
    db: EmailDatabase,
) -> None:
    st.markdown(
        f"""
        <div style="background:#F8F9FD;border:1px solid #E5E7EB;border-radius:10px;padding:12px 14px;margin-bottom:12px;">
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;font-size:13.5px;">
                <div>Total Selected: <strong>{total_selected}</strong></div>
                <div style="color:#16A36A;">Eligible: <strong>{len(eligible_contacts)}</strong></div>
                <div style="color:#475569;">Already Sent: <strong>{already_sent_count}</strong></div>
                <div style="color:#D97706;">Missing PDF: <strong>{missing_pdf_count}</strong></div>
            </div>
            <div style="margin-top:8px;padding-top:8px;border-top:1px solid #E5E7EB;font-size:14px;">
                Estimated Emails to Send: <strong>{len(eligible_contacts)}</strong>
                <span style="font-size:12px;color:#64748B;"> (individual sends, delay {delay_seconds}s)</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if eligible_contacts:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Company": c["company_name"],
                        "HR Email": c["email"],
                        "Assigned PDF": c["_pdf"]["filename"],
                    }
                    for c in eligible_contacts[:10]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        if len(eligible_contacts) > 10:
            st.caption(f"…and {len(eligible_contacts) - 10} more eligible contact(s).")

    b1, b2, b3 = st.columns(3)
    if b1.button("Cancel", width="stretch"):
        st.rerun()
    if b2.button("Review Emails", width="stretch"):
        if eligible_contacts:
            st.session_state["sc_preview_id"] = eligible_contacts[0]["id"]
        st.rerun()
    if b3.button(
        "Confirm & Send",
        type="primary",
        disabled=len(eligible_contacts) == 0,
        width="stretch",
    ):
        camp_id = db.create_campaign(
            name=f"{'All Unsent' if mode == 'all_unsent' else 'Manual'} Campaign ({datetime.datetime.now().strftime('%d %b %H:%M')})",
            mode=mode,
            total_selected=total_selected,
            eligible_count=len(eligible_contacts),
            already_sent_count=already_sent_count,
            missing_pdf_count=missing_pdf_count,
        )
        st.session_state["send_job"] = {
            "status": "running",
            "campaign_id": camp_id,
            "queue_ids": [c["id"] for c in eligible_contacts],
            "index": 0,
            "sent": 0,
            "failed": 0,
            "skipped": 0,
            "current_company": "",
            "delay_seconds": int(delay_seconds),
            "max_retries": config.max_send_retries,
            "last_message": "Starting safe sequential campaign…",
            "results": [],
        }
        st.rerun()


def render_send_center_page(config: AppConfig, db: EmailDatabase) -> None:
    auth = get_auth_status(config.credentials_path, config.token_path)
    render_page_header(
        title="Send Center",
        subtitle="Smart bulk outreach with per-contact PDF enforcement and permanent duplicate-send protection.",
        right_badge_html=render_connection_badge(auth),
    )

    all_contacts = db.get_contacts()
    summary = classify_contacts_for_sending(config, db, all_contacts)
    default_resume = get_default_resume_info(config, db)
    test_status = db.get_test_verification_status()
    profile_ok, _ = validate_sender_profile(config)
    sent_today = db.get_live_sent_today_count()

    # ---- 4 KPI SUMMARY CARDS ----
    with st.container(key="kpi_row"):
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card(
                label="Total HR Contacts",
                value=summary["total"],
                description=f"{summary['not_yet_sent']} not yet sent",
                icon_name="users",
                icon_color=COLORS["primary"],
                icon_bg=COLORS["purple_light"],
                dot_color=COLORS["primary"],
            )
        with k2:
            render_kpi_card(
                label="Successfully Sent",
                value=len(summary["already_sent"]),
                description=f"{sent_today} sent today / limit {config.daily_send_limit}",
                icon_name="check-circle",
                icon_color=COLORS["success"],
                icon_bg=COLORS["success_bg"],
                dot_color=COLORS["success"],
            )
        with k3:
            render_kpi_card(
                label="Ready to Send",
                value=len(summary["eligible"]),
                description="Eligible with assigned PDF",
                icon_name="send",
                icon_color=COLORS["blue"],
                icon_bg=COLORS["blue_light"],
                dot_color=COLORS["blue"],
            )
        with k4:
            render_kpi_card(
                label="Missing PDF",
                value=len(summary["missing_pdf"]),
                description="Blocked until PDF assigned" if summary["missing_pdf"] else "All contacts have PDFs",
                icon_name="alert-triangle",
                icon_color=COLORS["warning"],
                icon_bg=COLORS["warning_bg"],
                dot_color=COLORS["warning"] if summary["missing_pdf"] else COLORS["success"],
            )

    # ---- GMAIL INTEGRATION & PROFILE COMPLETION ----
    left_col, right_col = st.columns(2)
    with left_col:
        with st.container(border=True, key="gmail_integ_card"):
            st.markdown(
                '<div class="hc-card-title">Gmail Integration</div>'
                '<div class="hc-card-sub">OAuth 2.0 sending connection (no passwords stored)</div>',
                unsafe_allow_html=True,
            )
            if auth["authenticated"]:
                ts = _token_last_updated_label(config.token_path)
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:6px 0 10px 0;">
                        <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                            {gmail_logo_svg(26)}
                            <div>
                                <div style="display:flex;align-items:center;gap:6px;">
                                    <span class="hc-dot hc-dot-green"></span>
                                    <span style="font-size:13.5px;font-weight:700;color:#111827;">{html.escape(auth['email'] or 'Authorized Gmail')}</span>
                                </div>
                                <div style="font-size:12px;color:#64748B;">OAuth active{(' · Updated ' + ts) if ts else ''}</div>
                            </div>
                        </div>
                        <div class="hc-big-check">{icon_svg("check-circle", 22, "#16A36A")}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button("Disconnect Gmail", key="sc_disconnect"):
                    disconnect_gmail(config.token_path)
                    st.rerun()
            elif auth["has_client_file"]:
                if st.button("Connect Gmail (OAuth 2.0)", type="primary", key="sc_connect"):
                    try:
                        with st.spinner("Waiting for Google OAuth consent…"):
                            authenticate_with_oauth(config.credentials_path, config.token_path)
                        st.rerun()
                    except GmailAuthError as exc:
                        st.error(str(exc))
            else:
                if auth.get("is_cloud"):
                    st.info(
                        "**Cloud Gmail Setup (Render):** Interactive browser OAuth runs only on your local computer. "
                        "Copy the contents of your local `token.json` into the **`GMAIL_TOKEN_JSON`** secret env var "
                        "(and optionally `credentials.json` into `GMAIL_CREDENTIALS_JSON`) in **Render → Environment**, "
                        "or mount them as Secret Files under `/etc/secrets/`."
                    )
                else:
                    st.warning(
                        "Place your Google Cloud OAuth 2.0 Desktop App file at `credentials.json` in the project root "
                        "to enable **Connect Gmail (OAuth 2.0)**."
                    )
                if st.button("Open Settings", key="sc_open_settings_oauth"):
                    st.session_state["active_page"] = "Settings"
                    st.rerun()

    with right_col:
        with st.container(border=True, key="profile_comp_card"):
            li_ok, _ = validate_profile_url(config.linkedin_url, ("linkedin.com",))
            gh_ok, _ = validate_profile_url(config.github_url, ("github.com",))
            lc_ok, _ = validate_profile_url(config.leetcode_url, ("leetcode.com",))
            done = int(li_ok) + int(gh_ok) + int(lc_ok)
            pct = int((done / 3) * 100)
            bar_color = "#16A36A" if done == 3 else "#5638F5"
            chips = "".join(
                f'<span class="hc-pill {"hc-pill-sent" if ok else "hc-pill-draft"}">{lbl}</span>'
                for lbl, ok in [("LinkedIn URL", li_ok), ("GitHub URL", gh_ok), ("LeetCode URL", lc_ok)]
            )
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;justify-content:space-between;">
                    <div class="hc-card-title">Profile Completion</div>
                    <span style="font-size:12px;font-weight:700;color:{bar_color};">{done}/3 complete</span>
                </div>
                <div class="hc-card-sub">Required HTTPS profile links for live outreach</div>
                <div class="hc-progress-track" style="margin:8px 0;">
                    <div class="hc-progress-fill" style="width:{pct}%;background:{bar_color};"></div>
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0;">{chips}</div>
                """,
                unsafe_allow_html=True,
            )
            if done < 3 and st.button("Complete Profile", key="sc_go_profile"):
                st.session_state["active_page"] = "Resume & Profile"
                st.rerun()

    # ---- TEST EMAIL VERIFICATION (REQUIRED BEFORE BULK SEND) ----
    with st.container(border=True, key="test_verify_card"):
        t_badge = (
            '<span class="hc-pill hc-pill-sent">Verified</span>'
            if test_status["verified"]
            else '<span class="hc-pill hc-pill-draft">Required First</span>'
        )
        c_info, c_email, c_pdf, c_btn, c_stat = st.columns([1.65, 1.65, 1.25, 1.25, 0.8])
        c_info.markdown(
            '<div class="hc-card-title" style="font-size:14px;">Test Email Verification</div>'
            '<div class="hc-card-sub" style="margin:0;">Verify OAuth & PDF before sending.</div>',
            unsafe_allow_html=True,
        )
        test_to = c_email.text_input(
            "Test Email",
            value=config.test_email_address or auth.get("email", ""),
            placeholder="your@gmail.com",
            label_visibility="collapsed",
        )
        c_pdf.text_input(
            "PDF",
            value=default_resume["filename"] if default_resume else "No PDF uploaded",
            disabled=True,
            label_visibility="collapsed",
        )
        can_test = auth["authenticated"] and default_resume is not None and bool(test_to.strip())
        if c_btn.button("Send Test Email", type="primary" if not test_status["verified"] else "secondary", disabled=not can_test, width="stretch"):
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
                            resume_path=default_resume["path"],
                            attachment_filename=default_resume["filename"],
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
                        resume_filename=default_resume["filename"],
                        resume_path=default_resume["stored_path"],
                        send_mode="test",
                        success=out.success,
                        gmail_message_id=out.message_id,
                        error_message=out.error_message,
                        attempts=out.attempts,
                    )
                    if out.success:
                        db.record_test_send_success(norm_em, out.message_id)
                        update_env_values({"TEST_EMAIL_ADDRESS": norm_em})
                        st.success("Test email sent! Smart Bulk Sending unlocked.")
                        st.rerun()
                    else:
                        st.error(out.error_message)
                except GmailAuthError as exc:
                    st.error(str(exc))
        c_stat.markdown(f'<div style="text-align:right;">{t_badge}</div>', unsafe_allow_html=True)

    # ---- LIVE SENDING PROGRESS DASHBOARD ----
    job = _init_send_job()
    if job["status"] in ("running", "paused", "stopped", "completed") and job["queue_ids"]:
        total_q = len(job["queue_ids"])
        done_q = min(job["index"], total_q)
        remaining_q = max(0, total_q - done_q)
        pct = int((done_q / max(1, total_q)) * 100)
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
                    <div class="hc-card-title">Live Sending Progress ({done_q} / {total_q})</div>
                    <span class="hc-pill {'hc-pill-sent' if job['status']=='completed' else 'hc-pill-pending'}">{job['status'].upper()}</span>
                </div>
                <div class="hc-progress-track" style="height:9px;margin:10px 0;">
                    <div class="hc-progress-fill" style="width:{pct}%;"></div>
                </div>
                <div style="display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:#334155;">
                    <span style="color:#16A36A;">Successfully Sent: <strong>{job['sent']}</strong></span>
                    <span style="color:#EF4444;">Failed: <strong>{job['failed']}</strong></span>
                    <span style="color:#5638F5;">Currently Sending: <strong>{1 if job['status']=='running' and remaining_q > 0 else 0}</strong></span>
                    <span>Remaining: <strong>{remaining_q}</strong></span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if job["last_message"]:
                st.caption(job["last_message"])
            if job["results"]:
                st.dataframe(pd.DataFrame(job["results"][-10:]), width="stretch", hide_index=True)

            pc1, pc2, pc3, pc4 = st.columns(4)
            if pc1.button("Pause", disabled=job["status"] != "running", width="stretch"):
                job["status"] = "paused"
                if job["campaign_id"]:
                    db.update_campaign_progress(job["campaign_id"], job["sent"], job["failed"], "paused")
                st.rerun()
            if pc2.button("Resume", type="primary", disabled=job["status"] != "paused", width="stretch"):
                job["status"] = "running"
                st.rerun()
            if pc3.button("Stop", disabled=job["status"] not in ("running", "paused"), width="stretch"):
                job["status"] = "stopped"
                if job["campaign_id"]:
                    db.update_campaign_progress(job["campaign_id"], job["sent"], job["failed"], "stopped")
                st.rerun()
            if pc4.button("Clear Progress", disabled=job["status"] == "running", width="stretch"):
                st.session_state.pop("send_job", None)
                st.rerun()

            if job["status"] == "running":
                if job["index"] >= total_q:
                    job["status"] = "completed"
                    job["last_message"] = "Bulk campaign completed."
                    if job["campaign_id"]:
                        db.update_campaign_progress(job["campaign_id"], job["sent"], job["failed"], "completed")
                    st.rerun()
                else:
                    cid = job["queue_ids"][job["index"]]
                    # ATOMIC DB TRANSACTION LOCK — blocks duplicates & concurrent races!
                    locked, lock_err = db.acquire_send_lock(cid)
                    if not locked:
                        job["skipped"] += 1
                        job["last_message"] = f"Blocked contact #{cid}: {lock_err}"
                        job["results"].append({"Company": f"#{cid}", "Email": "—", "PDF": "—", "Result": f"Blocked: {lock_err}"})
                        job["index"] += 1
                        st.rerun()

                    contact = db.get_contact_by_id(cid)
                    pdf_info = resolve_strict_contact_pdf(config, contact)
                    if not pdf_info["valid"]:
                        db.release_send_lock(cid)
                        job["skipped"] += 1
                        job["results"].append({"Company": contact["company_name"], "Email": contact["email"], "PDF": "MISSING", "Result": "Blocked: Missing PDF"})
                        job["index"] += 1
                        st.rerun()

                    try:
                        svc = get_gmail_service(config.credentials_path, config.token_path)
                        subj, body_txt, body_html = _effective_subject_body(config, db, contact)
                        out = send_single_email(
                            gmail_service=svc,
                            to_email=contact["email"],
                            subject=subj,
                            body=body_txt,
                            body_html=body_html,
                            resume_path=pdf_info["path"],
                            attachment_filename=pdf_info["filename"],
                            from_email=auth.get("email", ""),
                            max_retries=int(job["max_retries"]),
                        )
                        db.mark_send_result(
                            contact_id=contact["id"],
                            company_name=contact["company_name"],
                            recipient_email=contact["email"],
                            subject=subj,
                            body=body_txt,
                            body_html=body_html,
                            resume_filename=pdf_info["filename"],
                            resume_path=pdf_info["stored_path"],
                            send_mode="live",
                            success=out.success,
                            gmail_message_id=out.message_id,
                            error_message=out.error_message,
                            attempts=out.attempts,
                            campaign_id=job["campaign_id"],
                        )
                        if out.success:
                            job["sent"] += 1
                            job["results"].append({"Company": contact["company_name"], "Email": contact["email"], "PDF": pdf_info["filename"], "Result": "Successfully Sent"})
                            job["last_message"] = f"Sent to {contact['company_name']} with {pdf_info['filename']}."
                        else:
                            job["failed"] += 1
                            job["results"].append({"Company": contact["company_name"], "Email": contact["email"], "PDF": pdf_info["filename"], "Result": f"Failed: {out.error_message[:60]}"})
                            job["last_message"] = f"Failed for {contact['email']}: {out.error_message}"
                            if out.quota_exhausted:
                                job["status"] = "paused"
                                job["last_message"] = "Paused automatically: Gmail sending quota reached."
                                if job["campaign_id"]:
                                    db.update_campaign_progress(job["campaign_id"], job["sent"], job["failed"], "paused")
                                st.rerun()
                        if job["campaign_id"]:
                            db.update_campaign_progress(job["campaign_id"], job["sent"], job["failed"], "running")
                        job["index"] += 1
                        if job["index"] < total_q and job["status"] == "running":
                            time.sleep(float(job["delay_seconds"]))
                        st.rerun()
                    except GmailAuthError as exc:
                        db.release_send_lock(cid)
                        job["status"] = "paused"
                        job["last_message"] = f"Auth error (paused): {exc}"
                        st.rerun()

    # ---- SMART BULK EMAIL CONTROLS: OPTION A & OPTION B ----
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Smart Bulk Email Sending</div>'
            '<div class="hc-card-sub">Choose Option A to email all eligible unsent contacts, or Option B to select contacts manually.</div>',
            unsafe_allow_html=True,
        )
        m1, m2, m3 = st.columns([1.4, 1.4, 0.9])
        delay_sec = m3.number_input("Delay (sec)", 1, 300, value=config.send_delay_seconds)
        remaining_daily = max(0, config.daily_send_limit - sent_today)

        can_send_ready = auth["authenticated"] and test_status["verified"] and profile_ok and job["status"] != "running"
        if m1.button(
            f"Send to All Unsent Contacts ({len(summary['eligible'])})",
            type="primary",
            disabled=not (can_send_ready and len(summary["eligible"]) > 0),
            width="stretch",
        ):
            _bulk_confirmation_dialog(
                mode="all_unsent",
                total_selected=summary["not_yet_sent"],
                eligible_contacts=summary["eligible"][:remaining_daily],
                already_sent_count=len(summary["already_sent"]),
                missing_pdf_count=len(summary["missing_pdf"]),
                delay_seconds=int(delay_sec),
                config=config,
                db=db,
            )
        if m2.button("Select Contacts Manually", width="stretch"):
            st.session_state["sc_show_manual"] = True

        if not test_status["verified"]:
            st.caption("Complete Test Email Verification above to unlock sending.")
        elif not profile_ok:
            st.caption("Complete LinkedIn, GitHub, and LeetCode URLs to unlock sending.")
        elif summary["missing_pdf"]:
            st.warning(
                f"⚠ **{len(summary['missing_pdf'])}** contact(s) are missing an assigned PDF and are automatically excluded from bulk sending."
            )

        # ---- OPTION B: MANUAL CONTACT CHECKBOX SELECTION ----
        st.divider()
        fc1, fc2, fc3, fc4, fc5 = st.columns([1.8, 1.1, 1.1, 0.9, 0.9])
        q_search = fc1.text_input("Search", placeholder="Search company or HR email…", label_visibility="collapsed")
        q_comp = fc2.selectbox("Company", ["All Companies"] + db.get_distinct_companies(), label_visibility="collapsed")
        q_status = fc3.selectbox("Status", ["All", "Not Sent", "Already Sent", "Missing PDF", "Failed", "Blocked"], label_visibility="collapsed")
        if fc4.button("Select All Unsent", width="stretch"):
            st.session_state["sc_preselected_ids"] = [c["id"] for c in summary["eligible"]]
            st.rerun()
        if fc5.button("Deselect All", width="stretch"):
            st.session_state["sc_preselected_ids"] = []
            st.rerun()

        if not all_contacts:
            render_empty_state("users", "No HR contacts yet", "Add contacts and upload individual PDFs in HR Contacts.")
        else:
            pre_set = set(st.session_state.get("sc_preselected_ids", []))
            rows = []
            lookup = {}
            for c in all_contacts:
                if q_search.strip():
                    term = q_search.strip().lower()
                    if term not in c["company_name"].lower() and term not in c["email"].lower():
                        continue
                if q_comp != "All Companies" and c["company_name"] != q_comp:
                    continue
                is_sent = db.has_been_sent(c["email"], contact_id=c["id"])
                pdf_info = resolve_strict_contact_pdf(config, c)
                if q_status == "Not Sent" and is_sent:
                    continue
                if q_status == "Already Sent" and not is_sent:
                    continue
                if q_status == "Missing PDF" and (pdf_info["valid"] or is_sent):
                    continue
                if q_status == "Failed" and c["status"] != "Failed":
                    continue
                if q_status == "Blocked" and not c.get("is_blocked"):
                    continue

                if is_sent:
                    st_text = "Already Sent – Duplicate Sending Blocked"
                elif c.get("is_blocked"):
                    st_text = "Blocked / Opted Out"
                elif c["status"] == "Failed":
                    st_text = "Failed – Retry Available"
                elif not pdf_info["valid"]:
                    st_text = "Missing PDF"
                else:
                    st_text = "Not Sent (Eligible)"

                rows.append(
                    {
                        "Select": (c["id"] in pre_set) and (not is_sent),
                        "ID": c["id"],
                        "Company": c["company_name"],
                        "HR Email": c["email"],
                        "Assigned PDF": f"{pdf_info['filename']} ({pdf_info['size_bytes'] / 1024:.0f} KB)" if pdf_info["valid"] else "Missing PDF",
                        "Status": st_text,
                    }
                )
                lookup[c["id"]] = c

            if rows:
                edited = st.data_editor(
                    pd.DataFrame(rows),
                    width="stretch",
                    hide_index=True,
                    disabled=["ID", "Company", "HR Email", "Assigned PDF", "Status"],
                    column_config={"Select": st.column_config.CheckboxColumn("✓", width="small")},
                    key="sc_manual_editor",
                )
                sel_ids = edited.loc[edited["Select"] == True, "ID"].astype(int).tolist()  # noqa: E712
                sel_contacts = [lookup[cid] for cid in sel_ids if cid in lookup]
                sel_cls = classify_contacts_for_sending(config, db, sel_contacts)

                st.markdown(
                    f"**{len(sel_ids)} Contacts Selected** · "
                    f"<span style='color:#16A36A;font-weight:600;'>{len(sel_cls['eligible'])} Eligible</span> · "
                    f"<span style='color:#64748B;font-weight:600;'>{len(sel_cls['already_sent'])} Already Sent</span> · "
                    f"<span style='color:#D97706;font-weight:600;'>{len(sel_cls['missing_pdf'])} Missing PDF</span>",
                    unsafe_allow_html=True,
                )

                sb1, sb2 = st.columns([2, 1.2])
                if sb1.button(
                    f"Review & Send Selected ({len(sel_cls['eligible'])} Eligible)",
                    type="primary",
                    disabled=not (can_send_ready and len(sel_ids) > 0),
                    width="stretch",
                ):
                    _bulk_confirmation_dialog(
                        mode="manual",
                        total_selected=len(sel_ids),
                        eligible_contacts=sel_cls["eligible"][:remaining_daily],
                        already_sent_count=len(sel_cls["already_sent"]),
                        missing_pdf_count=len(sel_cls["missing_pdf"]),
                        delay_seconds=int(delay_sec),
                        config=config,
                        db=db,
                    )

                # Individual Email & PDF Preview before Sending
                if sel_contacts:
                    with st.expander("Preview Individual Email & Assigned PDF Before Sending", expanded=False):
                        pmap = {f"#{c['id']} · {c['company_name']} ({c['email']})": c for c in sel_contacts}
                        p_key = st.selectbox("Preview contact", list(pmap.keys()), key="sc_prev_pick")
                        p_contact = pmap[p_key]
                        p_pdf = resolve_strict_contact_pdf(config, p_contact)
                        p_subj, p_body, p_html = _effective_subject_body(config, db, p_contact)

                        render_gmail_preview_card(
                            subject=p_subj,
                            sender_name=config.sender_name,
                            sender_email=auth.get("email") or config.sender_email,
                            recipient_company=p_contact["company_name"],
                            recipient_email=p_contact["email"],
                            body_text=p_body,
                            body_html=p_html,
                            resume_path=p_pdf["path"] if p_pdf["valid"] else None,
                            resume_filename_override=p_pdf["filename"],
                            resume_badge="Custom Resume" if p_pdf["valid"] else "No Resume",
                            status_label=p_contact["status"],
                            approved=bool(p_contact["approved"]),
                        )

                        if p_pdf["valid"] and p_pdf["path"]:
                            if st.button("Preview Assigned PDF", key=f"sc_show_pdf_{p_contact['id']}"):
                                render_pdf_preview(p_pdf["path"], height=360)

                        with st.form(f"sc_edit_form_{p_contact['id']}"):
                            new_s = st.text_input("Edit Subject", value=p_subj)
                            new_b = st.text_area("Edit Body", value=p_body, height=200)
                            up_p = st.file_uploader("Change PDF Attachment", type=["pdf"])
                            e1, e2 = st.columns(2)
                            if e1.form_submit_button("Save Draft", width="stretch"):
                                fname = p_pdf["filename"]
                                if up_p is not None:
                                    _, fname = save_contact_custom_resume(config, db, p_contact["id"], up_p.getvalue(), up_p.name)
                                db.save_draft_and_approval(p_contact["id"], new_s, new_b, fname, False, render_body_to_safe_html(new_b))
                                st.success("Saved.")
                                st.rerun()
                            if e2.form_submit_button("Approve Email", type="primary", width="stretch"):
                                fname = p_pdf["filename"]
                                if up_p is not None:
                                    _, fname = save_contact_custom_resume(config, db, p_contact["id"], up_p.getvalue(), up_p.name)
                                db.save_draft_and_approval(p_contact["id"], new_s, new_b, fname, True, render_body_to_safe_html(new_b))
                                st.success("Approved.")
                                st.rerun()
