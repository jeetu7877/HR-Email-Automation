"""Resume & Profile page synced with Resume Library for default fallback."""

from __future__ import annotations

import streamlit as st

from config import AppConfig, load_config, update_env_values
from database import EmailDatabase
from email_sender import validate_sender_profile
from resume_manager import (
    delete_library_resume,
    get_default_resume_info,
    list_all_available_resumes,
    save_library_resume,
)
from ui.components import render_page_header, render_pdf_preview


def render_profile_page(config: AppConfig, db: EmailDatabase | None = None) -> None:
    if db is None:
        db = EmailDatabase(config.database_path)

    render_page_header(
        title="Resume & Profile",
        subtitle="Manage your candidate details and default fallback resume used when contacts have no custom PDF.",
        right_badge_html='<span class="hc-pill hc-pill-default">Default Fallback</span>',
    )

    tab_profile, tab_default_resume = st.tabs(["Candidate Profile", "Default Resume PDF"])

    with tab_profile:
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Personal & Academic Details</div>'
                '<div class="hc-card-sub">Saved locally to <code>.env</code> (gitignored). Nothing is fabricated.</div>',
                unsafe_allow_html=True,
            )
            with st.form("candidate_profile_form"):
                c1, c2 = st.columns(2)
                full_name = c1.text_input("Full Name", value=config.sender_name)
                email = c2.text_input("Email", value=config.sender_email, placeholder="you@gmail.com")

                c3, c4 = st.columns(2)
                phone = c3.text_input("Phone", value=config.sender_phone, placeholder="+91-XXXXXXXXXX")
                college = c4.text_input("College", value=config.sender_institution)

                c5, c6, c7, c8 = st.columns(4)
                degree = c5.text_input("Degree", value=config.sender_degree, placeholder="e.g. B.Tech")
                branch = c6.text_input("Branch", value=config.sender_branch, placeholder="e.g. CSE")
                grad_year = c7.text_input("Graduation Year", value=config.sender_graduation_year, placeholder="e.g. 2027")
                cgpa = c8.text_input("CGPA", value=config.sender_cgpa, placeholder="Optional")

                skills = st.text_area(
                    "Skills",
                    value=config.sender_skills,
                    placeholder="e.g. Python, C++, Data Structures, React, SQL",
                    height=80,
                )

                l1, l2, l3 = st.columns(3)
                linkedin = l1.text_input("LinkedIn", value=config.linkedin_url, placeholder="https://www.linkedin.com/in/...")
                github = l2.text_input("GitHub", value=config.github_url, placeholder="https://github.com/...")
                leetcode = l3.text_input("LeetCode", value=config.leetcode_url, placeholder="https://leetcode.com/u/...")

                if st.form_submit_button("Save Profile", type="primary"):
                    update_env_values(
                        {
                            "SENDER_NAME": full_name,
                            "SENDER_EMAIL": email,
                            "SENDER_PHONE": phone,
                            "SENDER_INSTITUTION": college,
                            "SENDER_DEGREE": degree,
                            "SENDER_BRANCH": branch,
                            "SENDER_GRADUATION_YEAR": grad_year,
                            "SENDER_CGPA": cgpa,
                            "SENDER_SKILLS": skills,
                            "LINKEDIN_URL": linkedin,
                            "GITHUB_URL": github,
                            "LEETCODE_URL": leetcode,
                        }
                    )
                    st.success("Profile saved locally.")
                    st.rerun()

            ok, issues = validate_sender_profile(load_config())
            if ok:
                st.success("LinkedIn, GitHub & LeetCode profile URLs verified.")
            else:
                st.warning("Required before live sending:\n" + "\n".join(f"- {i}" for i in issues))

    with tab_default_resume:
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Upload or Switch Default Resume</div>'
                '<div class="hc-card-sub">Contacts without an individual custom PDF automatically receive this default resume.</div>',
                unsafe_allow_html=True,
            )
            up = st.file_uploader("Upload default PDF resume", type=["pdf"], key="profile_default_up")
            if up is not None and st.button("Save as Default Resume", type="primary"):
                try:
                    save_library_resume(
                        config=config,
                        db=db,
                        raw_bytes=up.getvalue(),
                        original_filename=up.name,
                        display_name=up.name.rsplit(".", 1)[0].replace("_", " "),
                        category="General",
                        set_as_default=True,
                    )
                    update_env_values({"DEFAULT_RESUME_FILENAME": up.name})
                    st.success(f"Saved `{up.name}` as Default Resume.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

        items = list_all_available_resumes(config, db)
        default_info = get_default_resume_info(config, db)
        if default_info:
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                c1.markdown(
                    f"**Current Default:** `{default_info['filename']}` · "
                    f"{default_info['size_bytes'] / 1024:.1f} KB · SHA-256 `{default_info['digest']}`"
                )
                c2.download_button(
                    "Download PDF",
                    data=default_info["path"].read_bytes(),
                    file_name=default_info["filename"],
                    mime="application/pdf",
                    width="stretch",
                )
                if items:
                    names = [f"{r['display_name']} ({r['filename']})" for r in items]
                    cur_i = next(
                        (i for i, r in enumerate(items) if r["stored_path"] == default_info["stored_path"]),
                        0,
                    )
                    s1, s2, s3 = st.columns([2.5, 1, 1])
                    picked = s1.selectbox("Switch default from Resume Library", names, index=cur_i, label_visibility="collapsed")
                    sel_entry = items[names.index(picked)]
                    if s2.button("Set Default", width="stretch", disabled=bool(sel_entry["is_default"])):
                        db.set_default_library_resume(sel_entry["id"])
                        update_env_values({"DEFAULT_RESUME_FILENAME": sel_entry["filename"]})
                        st.rerun()
                    if s3.button("Remove", width="stretch"):
                        delete_library_resume(config, db, sel_entry["id"])
                        st.rerun()

                render_pdf_preview(default_info["path"], height=440)
        else:
            st.info("No default resume uploaded yet. Upload one above or manage multiple PDFs in Resume Library.")
