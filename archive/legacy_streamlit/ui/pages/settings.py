"""Settings page for HR Connect AI (never exposes OAuth tokens or secrets)."""

from __future__ import annotations

import streamlit as st

from config import AppConfig, DEFAULT_SUBJECT, update_env_values
from database import EmailDatabase
from email_sender import build_personalized_body
from gmail_auth import GmailAuthError, authenticate_with_oauth, disconnect_gmail, get_auth_status
from resume_manager import list_all_available_resumes
from ui.components import render_page_header


def render_settings_page(config: AppConfig, db: EmailDatabase) -> None:
    render_page_header(
        title="Settings",
        subtitle="Configure Gmail OAuth, templates, sending limits, resume defaults, and notifications.",
        right_badge_html='<span class="hc-pill hc-pill-approved">Protected Local Config</span>',
    )

    # 1. Gmail Account Settings
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Gmail Account Settings</div>'
            '<div class="hc-card-sub">OAuth tokens and client secrets are strictly protected on disk and never rendered in the UI.</div>',
            unsafe_allow_html=True,
        )
        auth = get_auth_status(config.credentials_path, config.token_path)
        env_mode = "Cloud (Headless)" if auth.get("is_cloud") else "Local Desktop"
        st.write(f"**Runtime Mode:** `{env_mode}`")
        st.write(
            f"**OAuth Client (`{auth['credentials_filename']}`):** "
            f"{'Configured (' + auth['credential_source'] + ')' if auth['has_client_file'] else 'Not configured'}"
        )
        st.write(
            f"**OAuth Token (`token.json`):** "
            f"{'Configured (' + auth['token_source'] + ')' if auth['has_token_file'] else 'Not configured'}"
        )
        st.write(f"**Connection Status:** {'Connected' if auth['authenticated'] else 'Disconnected'}")
        if auth["authenticated"]:
            st.write(f"**Connected Gmail:** `{auth['email'] or 'Authorized Account'}`")
        st.caption("Authorized scopes: " + ", ".join(auth["scopes"]))

        g1, g2 = st.columns(2)
        if not auth["authenticated"] and auth.get("is_cloud"):
            st.info(
                "To connect Gmail on Render without committing secrets to GitHub:\n"
                "1. Open your local project folder (where Gmail is already connected).\n"
                "2. In **Render → Environment**, add secret **`GMAIL_TOKEN_JSON`** (paste full JSON of local `token.json`) "
                "and optionally **`GMAIL_CREDENTIALS_JSON`** (from local `credentials.json`).\n"
                "3. Save changes — Render auto-restarts and shows **Gmail Connected**.\n\n"
                "*(Tip: Also set **`APP_PASSWORD`** in Render → Environment so only you can access your deployed CRM and Gmail!)*"
            )
        elif not auth["authenticated"] and auth["has_client_file"]:
            if g1.button("Connect Gmail (OAuth 2.0)", type="primary"):
                try:
                    with st.spinner("Waiting for Google OAuth consent..."):
                        authenticate_with_oauth(config.credentials_path, config.token_path)
                    st.success("Gmail connected!")
                    st.rerun()
                except GmailAuthError as exc:
                    st.error(str(exc))
        elif not auth["authenticated"]:
            st.warning(
                "Place `credentials.json` (Google Cloud OAuth 2.0 Desktop App file) in the project root to connect Gmail locally."
            )
        if auth["authenticated"]:
            if g2.button("Logout / Disconnect Gmail"):
                disconnect_gmail(config.token_path)
                st.info("Disconnected Gmail and removed local OAuth token.")
                st.rerun()

    # 2. Default Subject, Sending Delay & Resume Settings
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Email Defaults, Sending Delay & Resume</div>',
            unsafe_allow_html=True,
        )
        lib_items = list_all_available_resumes(config, db)
        pdfs = [item["filename"] for item in lib_items]
        with st.form("settings_defaults_form"):
            default_subject = st.text_input("Default Email Subject", value=config.default_subject)
            c1, c2, c3, c4 = st.columns(4)
            daily_limit = c1.number_input("Daily Send Limit", 1, 500, value=config.daily_send_limit)
            batch_limit = c2.number_input("Default Batch Size", 1, 100, value=config.batch_send_limit)
            delay_sec = c3.number_input("Sending Delay (sec)", 1, 300, value=config.send_delay_seconds)
            max_retries = c4.number_input("Max Retries (0–3)", 0, 3, value=config.max_send_retries)

            if pdfs:
                cur_idx = pdfs.index(config.default_resume_filename) if config.default_resume_filename in pdfs else 0
                default_resume = st.selectbox("Default Resume Attachment", pdfs, index=cur_idx)
            else:
                default_resume = config.default_resume_filename
                st.caption("No PDF uploaded yet. Upload one on the Resume & Profile page.")

            st.markdown("**Notification Preferences**")
            n1, n2, n3 = st.columns(3)
            notify_complete = n1.checkbox(
                "Toast on batch complete", value=config.notify_on_batch_complete
            )
            notify_fail = n2.checkbox(
                "Highlight failed emails", value=config.notify_on_failure
            )
            notify_limit = n3.checkbox(
                "Daily limit warning", value=config.notify_daily_limit_warning
            )

            col_s, col_r = st.columns([1, 1])
            save_clicked = col_s.form_submit_button("Save Settings", type="primary", width="stretch")
            reset_subj = col_r.form_submit_button("Restore Default Subject", width="stretch")

            if reset_subj:
                update_env_values({"DEFAULT_SUBJECT": DEFAULT_SUBJECT})
                st.success("Restored default internship subject line.")
                st.rerun()

            if save_clicked:
                for item in lib_items:
                    if item["filename"] == default_resume:
                        db.set_default_library_resume(item["id"])
                        break
                update_env_values(
                    {
                        "DEFAULT_SUBJECT": default_subject,
                        "DAILY_SEND_LIMIT": str(daily_limit),
                        "BATCH_SEND_LIMIT": str(batch_limit),
                        "SEND_DELAY_SECONDS": str(delay_sec),
                        "MAX_SEND_RETRIES": str(max_retries),
                        "DEFAULT_RESUME_FILENAME": default_resume,
                        "NOTIFY_ON_BATCH_COMPLETE": "true" if notify_complete else "false",
                        "NOTIFY_ON_FAILURE": "true" if notify_fail else "false",
                        "NOTIFY_DAILY_LIMIT_WARNING": "true" if notify_limit else "false",
                    }
                )
                st.success("Settings saved to local `.env`.")
                st.rerun()

    # 3. Email Template Settings
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Email Template Settings</div>'
            '<div class="hc-card-sub">Supported placeholders: <code>{company_name}</code>, '
            '<code>{sender_name}</code>, <code>{sender_institution}</code>, <code>{linkedin_url}</code>, '
            '<code>{github_url}</code>, <code>{leetcode_url}</code>, <code>{signature}</code>.</div>',
            unsafe_allow_html=True,
        )
        default_tpl = db.get_default_template()
        base_tpl_body = (
            default_tpl["body"]
            if default_tpl
            else build_personalized_body(
                company_name="{company_name}",
                sender_name="{sender_name}",
                sender_institution="{sender_institution}",
                linkedin_url="{linkedin_url}",
                github_url="{github_url}",
                leetcode_url="{leetcode_url}",
            )
        )
        with st.form("settings_template_form"):
            t_name = st.text_input(
                "Template Name",
                value=default_tpl["name"] if default_tpl else "Default Internship Template",
            )
            t_subject = st.text_input(
                "Template Subject",
                value=default_tpl["subject"] if default_tpl else config.default_subject,
            )
            t_body = st.text_area("Template Body", value=base_tpl_body, height=240)
            if st.form_submit_button("Save as Default Template", type="primary"):
                try:
                    db.save_email_template(t_name, t_subject, t_body, is_default=True)
                    st.success(f"Saved default template '{t_name}'.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

        templates = db.get_email_templates()
        if templates:
            st.markdown("**Saved Templates**")
            for tpl in templates:
                tc1, tc2 = st.columns([4, 1])
                badge = " (Default)" if tpl["is_default"] else ""
                tc1.write(f"**{tpl['name']}**{badge} — `{tpl['subject'][:60]}`")
                if tc2.button("Delete", key=f"del_tpl_{tpl['id']}", width="stretch"):
                    db.delete_email_template(tpl["id"])
                    st.rerun()
