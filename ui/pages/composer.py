"""Gmail-inspired Email Composer with automatic per-contact resume attachment."""

from __future__ import annotations

import streamlit as st

from config import AppConfig
from database import EmailDatabase
from email_sender import build_personalized_body, build_signature, render_body_to_safe_html
from resume_manager import (
    list_all_available_resumes,
    resolve_contact_resume,
    save_contact_custom_resume,
)
from ui.components import render_empty_state, render_page_header, resume_badge_html


def _build_body(config: AppConfig, db: EmailDatabase, company_name: str) -> str:
    tpl = db.get_default_template()
    return build_personalized_body(
        company_name=company_name,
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


def render_composer_page(config: AppConfig, db: EmailDatabase) -> None:
    render_page_header(
        title="Email Composer",
        subtitle="Write personalized emails. Each HR receives an individual message with their assigned resume.",
        right_badge_html='<span class="hc-pill hc-pill-approved">No CC / BCC</span>',
    )

    editable = db.get_contacts(statuses=["Pending", "Draft", "Failed"])
    if not editable:
        render_empty_state(
            "pen-line",
            "No editable contacts available",
            "Add or import HR contacts first. Sent contacts remain locked.",
        )
        return

    library_resumes = list_all_available_resumes(config, db)
    left_col, right_col = st.columns([0.95, 2.05], gap="medium")

    # ------------------------------------------------------------------
    # LEFT PANEL: Recipient Selection + Assigned Resume Info
    # ------------------------------------------------------------------
    with left_col:
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Recipient</div>'
                '<div class="hc-card-sub">Select an HR contact to load their personalized resume.</div>',
                unsafe_allow_html=True,
            )

            label_map = {
                f"#{c['id']} · {c['company_name']} ({c['email']})": c for c in editable
            }
            all_labels = list(label_map.keys())
            default_idx = 0
            pre_ids = st.session_state.get("composer_selected_ids", [])
            preferred_id = pre_ids[0] if pre_ids else st.session_state.get("preview_contact_id")
            if preferred_id:
                for i, lbl in enumerate(all_labels):
                    if label_map[lbl]["id"] == preferred_id:
                        default_idx = i
                        break

            chosen_label = st.selectbox("Select Contact", all_labels, index=default_idx)
            contact = label_map[chosen_label]
            st.session_state["preview_contact_id"] = contact["id"]

            res_info = resolve_contact_resume(config, db, contact)

            st.divider()
            st.markdown(f"**Company:** {contact['company_name']}")
            if contact.get("hr_name"):
                st.markdown(f"**HR Name:** {contact['hr_name']}")
            st.markdown(f"**HR Email:** `{contact['email']}`")
            st.markdown(
                f"**Resume:** {resume_badge_html(res_info['badge'])}",
                unsafe_allow_html=True,
            )
            if res_info["valid"]:
                st.caption(f"{res_info['filename']} ({res_info['size_bytes'] / 1024:.1f} KB)")
            else:
                st.caption("No resume assigned or uploaded yet.")

    # ------------------------------------------------------------------
    # RIGHT PANEL: Gmail-like Editor & Attachment Override
    # ------------------------------------------------------------------
    with right_col:
        ctx_key = f"single_{contact['id']}"
        if st.session_state.get("composer_ctx") != ctx_key:
            st.session_state["composer_ctx"] = ctx_key
            tpl_def = db.get_default_template()
            st.session_state["composer_subject"] = (
                contact["subject"]
                or (tpl_def["subject"] if tpl_def else config.default_subject)
            )
            st.session_state["composer_body"] = (
                contact["body"] or _build_body(config, db, contact["company_name"])
            )

        with st.container(border=True):
            st.text_input("To (individual recipient only)", value=contact["email"], disabled=True)
            st.text_input("Subject", key="composer_subject")

            tb1, tb2, tb3, tb4, tb5 = st.columns(5)
            if tb1.button("Bold", width="stretch"):
                st.session_state["composer_body"] += " **bold text**"
                st.rerun()
            if tb2.button("Italic", width="stretch"):
                st.session_state["composer_body"] += " *italic text*"
                st.rerun()
            if tb3.button("Bullet", width="stretch"):
                st.session_state["composer_body"] += "\n- Highlight point"
                st.rerun()
            if tb4.button("Link", width="stretch"):
                st.session_state["composer_body"] += " [Label](https://example.com)"
                st.rerun()
            if tb5.button("Signature", width="stretch"):
                sig = build_signature(
                    sender_name=config.sender_name,
                    sender_institution=config.sender_institution,
                    sender_degree=config.sender_degree,
                    sender_branch=config.sender_branch,
                    sender_graduation_year=config.sender_graduation_year,
                    sender_phone=config.sender_phone,
                    sender_email=config.sender_email,
                )
                st.session_state["composer_body"] += f"\n\nBest regards,\n{sig}"
                st.rerun()

            body_val = st.text_area("Email Body", key="composer_body", height=255)

            # Attachment Switcher (Library or Upload Custom PDF right here)
            with st.expander(
                f"Resume Attachment: {res_info['filename'] or 'None'} ({res_info['badge']})"
            ):
                if library_resumes:
                    lib_choices = ["Use Default Resume"] + [
                        f"{r['display_name']} ({r['filename']})" for r in library_resumes
                    ]
                    cur_idx = 0
                    for i, r in enumerate(library_resumes):
                        if r["stored_path"] == (contact.get("resume_path") or ""):
                            cur_idx = i + 1
                            break
                    ac1, ac2 = st.columns([2.5, 1])
                    picked = ac1.selectbox(
                        "Switch resume from library",
                        lib_choices,
                        index=cur_idx,
                        key=f"comp_lib_{contact['id']}",
                    )
                    if ac2.button("Apply", width="stretch", key=f"comp_apply_{contact['id']}"):
                        if picked == "Use Default Resume":
                            db.set_contact_resume(contact["id"], "", "")
                        else:
                            entry = library_resumes[lib_choices.index(picked) - 1]
                            db.set_contact_resume(contact["id"], entry["stored_path"], entry["filename"])
                        st.success("Updated contact resume attachment.")
                        st.rerun()

                up_custom = st.file_uploader(
                    "Or upload a custom PDF for this contact",
                    type=["pdf"],
                    key=f"comp_up_{contact['id']}",
                )
                if up_custom is not None and st.button(
                    "Attach Custom PDF", key=f"comp_save_up_{contact['id']}"
                ):
                    try:
                        _, saved_name = save_contact_custom_resume(
                            config, db, contact["id"], up_custom.getvalue(), up_custom.name
                        )
                        st.success(f"Attached `{saved_name}` to {contact['company_name']}.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

            # Buttons: Save Draft | Preview | Reset Template
            a1, a2, a3 = st.columns(3)
            if a1.button("Save Draft", type="primary", width="stretch"):
                subj = st.session_state["composer_subject"].strip()
                raw_b = body_val.strip()
                if not subj or not raw_b:
                    st.error("Subject and email body are required.")
                else:
                    db.save_draft_and_approval(
                        contact_id=contact["id"],
                        subject=subj,
                        body=raw_b,
                        body_html=render_body_to_safe_html(raw_b),
                        resume_filename=res_info["filename"],
                        approved=False,
                    )
                    st.success("Draft saved (approval remains manual).")
                    st.rerun()

            if a2.button("Preview", width="stretch"):
                subj = st.session_state["composer_subject"].strip()
                raw_b = body_val.strip()
                if subj and raw_b:
                    db.save_draft_and_approval(
                        contact_id=contact["id"],
                        subject=subj,
                        body=raw_b,
                        body_html=render_body_to_safe_html(raw_b),
                        resume_filename=res_info["filename"],
                        approved=False,
                    )
                st.session_state["preview_contact_id"] = contact["id"]
                st.session_state["active_page"] = "Email Preview"
                st.rerun()

            if a3.button("Reset Template", width="stretch"):
                st.session_state["composer_subject"] = config.default_subject
                st.session_state["composer_body"] = _build_body(config, db, contact["company_name"])
                st.rerun()
