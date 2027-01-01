"""Realistic email client Preview & Approval page with attachment selector."""

from __future__ import annotations

import streamlit as st

from config import AppConfig
from database import EmailDatabase
from email_sender import build_personalized_body, render_body_to_safe_html
from gmail_auth import get_auth_status
from resume_manager import (
    list_all_available_resumes,
    resolve_contact_resume,
    save_contact_custom_resume,
)
from ui.components import (
    render_empty_state,
    render_gmail_preview_card,
    render_page_header,
    render_pdf_preview,
)


def render_preview_page(config: AppConfig, db: EmailDatabase) -> None:
    render_page_header(
        title="Email Preview",
        subtitle="Inspect the exact email and attached resume PDF before explicit approval.",
        right_badge_html='<span class="hc-pill hc-pill-pending">Manual Approval</span>',
    )

    contacts = db.get_contacts(statuses=["Pending", "Draft", "Failed"])
    if not contacts:
        render_empty_state(
            "eye",
            "No emails waiting for preview",
            "Add HR contacts or save drafts first. Sent applications are in Sent Emails.",
        )
        return

    auth = get_auth_status(config.credentials_path, config.token_path)
    sender_email = auth.get("email") or config.sender_email or "Not connected yet"
    library_resumes = list_all_available_resumes(config, db)

    label_map = {
        f"#{c['id']} · {c['company_name']} <{c['email']}> · {'APPROVED' if c['approved'] else c['status']}": c
        for c in contacts
    }
    labels = list(label_map.keys())
    default_idx = 0
    pref_id = st.session_state.get("preview_contact_id")
    if pref_id:
        for i, lbl in enumerate(labels):
            if label_map[lbl]["id"] == pref_id:
                default_idx = i
                break

    chosen = st.selectbox("Select email to preview", labels, index=default_idx)
    contact = label_map[chosen]
    st.session_state["preview_contact_id"] = contact["id"]

    res_info = resolve_contact_resume(config, db, contact)
    current_subject = contact["subject"] or config.default_subject
    current_body = contact["body"] or build_personalized_body(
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
    )
    current_html = contact.get("body_html") or render_body_to_safe_html(current_body)

    # Realistic Email Client Card
    render_gmail_preview_card(
        subject=current_subject,
        sender_name=config.sender_name,
        sender_email=sender_email,
        recipient_company=contact["company_name"],
        recipient_email=contact["email"],
        body_text=current_body,
        body_html=current_html,
        resume_path=res_info["path"] if res_info["valid"] else None,
        resume_filename_override=res_info["filename"],
        resume_badge=res_info["badge"],
        status_label=contact["status"],
        approved=bool(contact["approved"]),
    )

    if res_info["valid"] and res_info["path"]:
        with st.expander(f"Preview PDF Attachment — {res_info['filename']} ({res_info['size_bytes'] / 1024:.1f} KB)"):
            st.download_button(
                f"Download {res_info['filename']}",
                data=res_info["path"].read_bytes(),
                file_name=res_info["filename"],
                mime="application/pdf",
            )
            render_pdf_preview(res_info["path"], height=400)

    # Main Action Buttons: EDIT EMAIL & APPROVE EMAIL
    edit_key = f"prev_edit_open_{contact['id']}"
    b1, b2, b3 = st.columns([1, 1, 0.8])
    if b1.button("EDIT EMAIL", width="stretch", key=f"prev_btn_edit_{contact['id']}"):
        st.session_state[edit_key] = not st.session_state.get(edit_key, False)
        st.rerun()

    if b2.button(
        "APPROVED" if contact["approved"] else "APPROVE EMAIL",
        type="primary",
        width="stretch",
        disabled=bool(contact["approved"]),
        key=f"prev_btn_approve_{contact['id']}",
    ):
        if not res_info["valid"]:
            st.error("No valid resume PDF attached. Upload or assign a resume before approving.")
        else:
            db.save_draft_and_approval(
                contact_id=contact["id"],
                subject=current_subject,
                body=current_body,
                body_html=current_html,
                resume_filename=res_info["filename"],
                approved=True,
            )
            st.success(
                f"Approved email to **{contact['email']}** with `{res_info['filename']}`."
            )
            st.rerun()

    if b3.button(
        "Revoke Approval",
        width="stretch",
        disabled=not bool(contact["approved"]),
        key=f"prev_btn_revoke_{contact['id']}",
    ):
        db.revoke_approval(contact["id"])
        st.warning("Approval revoked.")
        st.rerun()

    # Inline Editor Panel (Subject + Body + PDF Attachment Change)
    if st.session_state.get(edit_key, False):
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Edit Email & Attachment</div>'
                '<div class="hc-card-sub">Changes update the preview immediately and never auto-send.</div>',
                unsafe_allow_html=True,
            )
            with st.form(f"prev_inline_form_{contact['id']}"):
                new_subj = st.text_input("Subject", value=current_subject)
                new_body = st.text_area("Complete Email Body", value=current_body, height=260)

                lib_choices = ["Keep Current Attachment", "Use Default Resume"] + [
                    f"{r['display_name']} ({r['filename']})" for r in library_resumes
                ]
                chosen_att = st.selectbox("Change PDF Attachment (from Library)", lib_choices)
                new_custom_pdf = st.file_uploader(
                    "Or upload a new custom PDF for this contact", type=["pdf"]
                )

                s1, s2 = st.columns(2)
                saved = s1.form_submit_button("Save Changes", type="primary", width="stretch")
                closed = s2.form_submit_button("Cancel", width="stretch")

                if closed:
                    st.session_state[edit_key] = False
                    st.rerun()

                if saved:
                    try:
                        if new_custom_pdf is not None:
                            _, fname = save_contact_custom_resume(
                                config, db, contact["id"], new_custom_pdf.getvalue(), new_custom_pdf.name
                            )
                        elif chosen_att == "Use Default Resume":
                            db.set_contact_resume(contact["id"], "", "")
                            fname = resolve_contact_resume(config, db, db.get_contact_by_id(contact["id"]))["filename"]
                        elif chosen_att != "Keep Current Attachment":
                            entry = library_resumes[lib_choices.index(chosen_att) - 2]
                            db.set_contact_resume(contact["id"], entry["stored_path"], entry["filename"])
                            fname = entry["filename"]
                        else:
                            fname = res_info["filename"]

                        db.save_draft_and_approval(
                            contact_id=contact["id"],
                            subject=new_subj,
                            body=new_body,
                            body_html=render_body_to_safe_html(new_body),
                            resume_filename=fname,
                            approved=False,
                        )
                        st.session_state[edit_key] = False
                        st.success("Email & attachment updated.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
