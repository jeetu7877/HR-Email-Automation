"""Resume Library page for managing role-specific PDF resumes."""

from __future__ import annotations

import streamlit as st

from config import AppConfig, update_env_values
from database import EmailDatabase
from resume_manager import (
    delete_library_resume,
    list_all_available_resumes,
    save_library_resume,
)
from ui.components import render_empty_state, render_page_header, render_pdf_preview

ROLE_CATEGORIES = [
    "General",
    "Software Engineering",
    "Full Stack",
    "Backend",
    "Frontend",
    "AI / ML",
    "Data Engineering",
    "Mobile",
    "DevOps",
    "Other",
]


def render_resume_library_page(config: AppConfig, db: EmailDatabase) -> None:
    items = list_all_available_resumes(config, db)
    render_page_header(
        title="Resume Library",
        subtitle="Store role-specific PDF resumes, set your default, and assign them to HR contacts.",
        right_badge_html=f'<span class="hc-pill hc-pill-pending">{len(items)} Resumes</span>',
    )

    # Upload Multiple PDFs Form
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Upload Resume PDFs</div>'
            '<div class="hc-card-sub">Validates genuine PDF headers, preserves exact original bytes, and stores securely inside <code>resumes/library/</code>.</div>',
            unsafe_allow_html=True,
        )
        uploaded_files = st.file_uploader(
            "Select one or more PDF resumes",
            type=["pdf"],
            accept_multiple_files=True,
            key="library_multi_upload",
        )
        if uploaded_files:
            c1, c2, c3 = st.columns([2, 1.3, 1])
            custom_name = c1.text_input(
                "Custom Name (used when uploading 1 PDF)",
                placeholder="e.g. Jeetu Yadav - Full Stack",
            )
            category = c2.selectbox("Category / Target Role", ROLE_CATEGORIES)
            make_default = c3.checkbox("Set as Default", value=len(items) == 0)

            if st.button("Add to Resume Library", type="primary"):
                saved = 0
                errors = []
                for f in uploaded_files:
                    try:
                        label = (
                            custom_name.strip()
                            if (len(uploaded_files) == 1 and custom_name.strip())
                            else f.name.rsplit(".", 1)[0].replace("_", " ")
                        )
                        save_library_resume(
                            config=config,
                            db=db,
                            raw_bytes=f.getvalue(),
                            original_filename=f.name,
                            display_name=label,
                            category=category,
                            set_as_default=make_default and saved == 0,
                        )
                        if make_default and saved == 0:
                            update_env_values({"DEFAULT_RESUME_FILENAME": f.name})
                        saved += 1
                    except ValueError as exc:
                        errors.append(f"{f.name}: {exc}")
                if saved:
                    st.success(f"Added {saved} resume(s) to your library.")
                for err in errors:
                    st.error(err)
                if saved:
                    st.rerun()

    if not items:
        render_empty_state(
            "folder-kanban",
            "Your Resume Library is empty",
            "Upload your General, Full Stack, Backend, or AI/ML resume PDFs above.",
        )
        return

    # Resume Cards Grid
    st.markdown("#### Saved Resumes")
    all_contacts = db.get_contacts(statuses=["Pending", "Draft", "Failed"])
    contact_map = {f"#{c['id']} · {c['company_name']} ({c['email']})": c["id"] for c in all_contacts}

    for entry in items:
        is_def = bool(entry["is_default"])
        with st.container(border=True):
            top_l, top_r = st.columns([3, 1.8])
            with top_l:
                badge_html = (
                    '<span class="hc-pill hc-pill-custom">Default Resume</span>'
                    if is_def
                    else f'<span class="hc-pill hc-pill-default">{entry["category"]}</span>'
                )
                st.markdown(
                    f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
                    f'<span style="font-size:0.94rem;font-weight:600;color:#0F172A;">{entry["display_name"]}</span>'
                    f'{badge_html}'
                    f'</div>'
                    f'<div style="font-size:0.76rem;color:#64748B;margin-top:3px;">'
                    f'{entry["filename"]} · {entry["file_size"] / 1024:.1f} KB · SHA-256 {entry["sha256_prefix"]}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with top_r:
                b1, b2, b3, b4 = st.columns(4)
                if b1.button("Preview", key=f"lib_pv_{entry['id']}", width="stretch"):
                    st.session_state[f"lib_show_{entry['id']}"] = not st.session_state.get(
                        f"lib_show_{entry['id']}", False
                    )
                b2.download_button(
                    "PDF",
                    data=entry["path"].read_bytes(),
                    file_name=entry["filename"],
                    mime="application/pdf",
                    key=f"lib_dl_{entry['id']}",
                    width="stretch",
                )
                if b3.button(
                    "Default",
                    key=f"lib_def_{entry['id']}",
                    disabled=is_def,
                    type="primary" if not is_def else "secondary",
                    width="stretch",
                ):
                    db.set_default_library_resume(entry["id"])
                    update_env_values({"DEFAULT_RESUME_FILENAME": entry["filename"]})
                    st.success(f"Set `{entry['filename']}` as default resume.")
                    st.rerun()
                if b4.button("Delete", key=f"lib_del_{entry['id']}", width="stretch"):
                    delete_library_resume(config, db, entry["id"])
                    st.success(f"Deleted `{entry['filename']}`.")
                    st.rerun()

            if st.session_state.get(f"lib_show_{entry['id']}", False):
                render_pdf_preview(entry["path"], height=400)

            if contact_map:
                with st.expander(f"Assign `{entry['filename']}` to HR Contacts"):
                    ac1, ac2 = st.columns([3, 1])
                    picked = ac1.multiselect(
                        "Select contacts",
                        list(contact_map.keys()),
                        key=f"lib_assign_sel_{entry['id']}",
                        label_visibility="collapsed",
                    )
                    if ac2.button(
                        "Assign",
                        key=f"lib_assign_btn_{entry['id']}",
                        type="primary",
                        disabled=not picked,
                        width="stretch",
                    ):
                        ids = [contact_map[lbl] for lbl in picked]
                        db.bulk_assign_resume(ids, entry["stored_path"], entry["filename"])
                        st.success(f"Assigned `{entry['filename']}` to {len(ids)} contact(s).")
                        st.rerun()
