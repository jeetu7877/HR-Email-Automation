"""HR Contacts page with full recruiter metadata, individual PDF upload, and permanent send status."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config import AppConfig, update_env_values
from database import EmailDatabase, load_dataframe_from_source
from resume_manager import (
    get_default_resume_info,
    list_all_available_resumes,
    remove_contact_custom_resume,
    resolve_strict_contact_pdf,
    save_contact_custom_resume,
    save_library_resume,
)
from ui.components import (
    initials_from_name,
    render_empty_state,
    render_page_header,
    render_pdf_preview,
)


def _contact_send_badge(db: EmailDatabase, contact: dict, pdf_info: dict) -> str:
    if db.has_been_sent(contact["email"], contact_id=contact["id"]):
        return "Already Sent – Duplicate Sending Blocked"
    if contact.get("is_blocked"):
        return "Blocked / Opted Out"
    if contact["status"] == "Failed":
        return "Failed – Retry Available"
    if not pdf_info["valid"]:
        return "Missing PDF"
    if contact.get("approved"):
        return "Ready (Approved)"
    return "Not Sent"


@st.dialog("Confirm Resume Assignment")
def _confirm_bulk_resume_dialog(
    config: AppConfig,
    db: EmailDatabase,
    selected_ids: list[int],
    already_assigned_ids: list[int],
    unassigned_ids: list[int],
    stored_path: str,
    filename: str,
    file_size: int,
    sha256_prefix: str,
    set_as_default: bool,
) -> None:
    st.markdown(
        f"""
        **PDF to assign:** `{filename}` ({file_size / 1024:.1f} KB)

        - Selected contacts: **{len(selected_ids)}**
        - Without a PDF (will assign safely): **{len(unassigned_ids)}**
        - Already have a PDF assigned: **{len(already_assigned_ids)}**
        """
    )
    if set_as_default:
        st.info("This PDF will also be saved as the **Default Resume** for newly imported contacts.")

    st.warning(
        f"**{len(already_assigned_ids)}** selected contact(s) already have a resume PDF assigned. "
        "Choose whether to preserve them or explicitly replace them."
    )
    confirm_replace = st.checkbox(
        f"I confirm replacing existing PDF assignments for {len(already_assigned_ids)} contact(s).",
        value=False,
    )
    c1, c2, c3 = st.columns(3)
    if c1.button("Cancel", width="stretch"):
        st.rerun()
    if c2.button(
        f"Keep Existing ({len(unassigned_ids)})",
        disabled=len(unassigned_ids) == 0,
        width="stretch",
    ):
        updated = db.bulk_assign_resume(
            selected_ids,
            stored_path,
            filename,
            resume_size=file_size,
            sha256_prefix=sha256_prefix,
            only_unassigned=True,
        )
        if set_as_default:
            update_env_values({"DEFAULT_RESUME_FILENAME": filename})
        st.session_state["_contacts_saved_banner"] = (
            f"✅ Assigned `{filename}` to **{updated}** unassigned contact(s). "
            f"Preserved **{len(already_assigned_ids)}** existing PDF assignment(s)."
        )
        st.rerun()
    if c3.button(
        f"Replace All ({len(selected_ids)})",
        type="primary",
        disabled=not confirm_replace,
        width="stretch",
    ):
        updated = db.bulk_assign_resume(
            selected_ids,
            stored_path,
            filename,
            resume_size=file_size,
            sha256_prefix=sha256_prefix,
            only_unassigned=False,
        )
        if set_as_default:
            update_env_values({"DEFAULT_RESUME_FILENAME": filename})
        st.session_state["_contacts_saved_banner"] = (
            f"✅ Assigned `{filename}` to **{updated}** contact(s) (replaced existing PDFs)."
        )
        st.rerun()


def render_contacts_page(config: AppConfig, db: EmailDatabase) -> None:
    all_contacts = db.get_contacts()
    sent_count = sum(1 for c in all_contacts if db.has_been_sent(c["email"], contact_id=c["id"]))
    render_page_header(
        title="HR Contacts",
        subtitle="Manage companies, recruiters, sending status, and dedicated per-company resume PDFs.",
        right_badge_html=f'<span class="hc-pill hc-pill-pending">{len(all_contacts)} Contacts · {sent_count} Sent</span>',
    )

    # Persistent confirmation banner surviving st.rerun() after saving imported contacts
    saved_banner = st.session_state.pop("_contacts_saved_banner", "")
    if saved_banner:
        st.success(saved_banner)

    qa1, qa2, qa3, qa4, qa_sp = st.columns([1.05, 1.0, 1.0, 1.05, 1.8])
    if qa1.button("Add Contact", type="primary", width="stretch"):
        st.session_state["contacts_panel"] = "add"
    if qa2.button("Import CSV", width="stretch"):
        st.session_state["contacts_panel"] = "import"
    if qa3.button("Import Excel", width="stretch"):
        st.session_state["contacts_panel"] = "import"
    if qa4.button("Import PDF List", width="stretch"):
        st.session_state["contacts_panel"] = "import"

    deep = st.session_state.pop("contacts_initial_tab", None)
    if deep in ("add", "import"):
        st.session_state["contacts_panel"] = deep

    active_panel = st.session_state.get("contacts_panel", "directory")
    library_resumes = list_all_available_resumes(config, db)

    # ------------------------------------------------------------------
    # Add Contact Drawer (All 7 fields + Individual PDF Upload)
    # ------------------------------------------------------------------
    if active_panel == "add":
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(
                '<div class="hc-card-title">Add HR Contact</div>'
                '<div class="hc-card-sub">Every contact can carry its own dedicated PDF resume. Never sent without a valid PDF.</div>',
                unsafe_allow_html=True,
            )
            if h2.button("Close", width="stretch", key="close_add_contact"):
                st.session_state["contacts_panel"] = "directory"
                st.rerun()

            with st.form("crm_add_contact_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                comp_name = c1.text_input("Company Name *", placeholder="e.g. Cognizant")
                hr_name = c2.text_input("HR Name (optional)", placeholder="Recruiter name")
                hr_email = c3.text_input("HR Email Address *", placeholder="recruiter@company.com")

                c4, c5 = st.columns(2)
                company_website = c4.text_input("Company Website (optional)", placeholder="https://company.com")
                job_role = c5.text_input("Job Role (optional)", placeholder="e.g. Software Engineering Intern")

                notes = st.text_input("Notes (optional)", placeholder="Referral, tech stack focus, follow-up notes...")

                r1, r2 = st.columns(2)
                lib_choices = ["None (upload or assign later)"] + [
                    f"{r['display_name']} ({r['filename']})" for r in library_resumes
                ]
                chosen_lib = r1.selectbox("Assign Resume from Library", lib_choices)
                custom_pdf = r2.file_uploader(
                    "Or Upload Dedicated PDF for this Contact",
                    type=["pdf"],
                    key="add_contact_pdf_upload",
                )

                if st.form_submit_button("Save HR Contact", type="primary"):
                    try:
                        r_path, r_name, r_size, r_ts = "", "", 0, ""
                        if chosen_lib != "None (upload or assign later)":
                            entry = library_resumes[lib_choices.index(chosen_lib) - 1]
                            r_path = entry["stored_path"]
                            r_name = entry["filename"]
                            r_size = int(entry["file_size"])
                            r_ts = entry["updated_at"]

                        new_id = db.add_contact(
                            company_name=comp_name,
                            raw_email=hr_email,
                            hr_name=hr_name,
                            company_website=company_website,
                            job_role=job_role,
                            notes=notes,
                            resume_path=r_path,
                            resume_filename=r_name,
                            resume_size=r_size,
                            resume_uploaded_at=r_ts,
                        )
                        if custom_pdf is not None:
                            save_contact_custom_resume(
                                config, db, new_id, custom_pdf.getvalue(), custom_pdf.name
                            )
                        db.sync_contacts_csv(config.contacts_dir / "hr_contacts.csv")
                        st.session_state["contacts_panel"] = "directory"
                        st.success(f"Added **{comp_name}** ({hr_email.strip().lower()}).")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    # ------------------------------------------------------------------
    # CSV / Excel Import (Duplicate-safe — never resets Sent history!)
    # ------------------------------------------------------------------
    if active_panel == "import":
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(
                '<div class="hc-card-title">Import HR Contacts (CSV / Excel / PDF List)</div>'
                '<div class="hc-card-sub">Upload a <strong>.csv</strong>, <strong>.xlsx</strong>, or a <strong>.pdf</strong> containing multiple companies &amp; HR email IDs. '
                'Duplicates are blocked and permanent sent history is never reset.</div>',
                unsafe_allow_html=True,
            )
            if h2.button("Close", width="stretch", key="close_import_contact"):
                st.session_state.pop("_import_cache_key", None)
                st.session_state.pop("_import_cache_df", None)
                st.session_state["contacts_panel"] = "directory"
                st.rerun()

            tpl_path = config.contacts_dir / "sample_template.csv"
            tpl_bytes = (
                tpl_path.read_bytes()
                if tpl_path.exists()
                else b"Company Name,HR Email ID\nExample Software Corp,hr@example.com\n"
            )
            st.download_button(
                "Download Sample CSV Template",
                data=tpl_bytes,
                file_name="hr_contacts_template.csv",
                mime="text/csv",
            )
            uploaded = st.file_uploader(
                "Upload .csv, .xlsx, or .pdf contact list file",
                type=["csv", "xlsx", "xls", "pdf"],
                key="crm_contacts_import_upload",
            )
            st.caption(
                "Important: After uploading, click **Confirm & Save Contacts** below to permanently save them into SQLite."
            )
            if uploaded is not None:
                try:
                    raw_bytes = uploaded.getvalue()
                    cache_key = (uploaded.name, len(raw_bytes))
                    if st.session_state.get("_import_cache_key") != cache_key:
                        import io

                        parsed_df = load_dataframe_from_source(
                            io.BytesIO(raw_bytes), filename=uploaded.name
                        )
                        st.session_state["_import_cache_key"] = cache_key
                        st.session_state["_import_cache_df"] = parsed_df.copy()

                    df = st.session_state["_import_cache_df"].copy()

                    if uploaded.name.lower().endswith(".pdf"):
                        st.info(
                            f"Extracted **{len(df)}** email row(s) from PDF `{uploaded.name}`. "
                            "Review/edit if needed, then click **Confirm & Save Contacts**."
                        )
                        df = st.data_editor(
                            df,
                            width="stretch",
                            hide_index=True,
                            key=f"pdf_extract_editor_{cache_key[1]}",
                        )

                    preview = db.preview_import_dataframe(df)
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Valid New", len(preview["valid_rows"]))
                    m2.metric("Duplicates Blocked", len(preview["duplicate_rows"]))
                    m3.metric("Invalid Emails", len(preview["invalid_rows"]))

                    # Prominent TOP Save button so users never miss it below a long table!
                    save_top_clicked = False
                    if preview["valid_rows"]:
                        save_top_clicked = st.button(
                            f"Confirm & Save {len(preview['valid_rows'])} Contact(s) to Database",
                            type="primary",
                            key="btn_confirm_import_top",
                            width="stretch",
                        )

                    if preview["valid_rows"]:
                        st.dataframe(pd.DataFrame(preview["valid_rows"]), width="stretch", hide_index=True)
                    if preview["duplicate_rows"]:
                        with st.expander(f"Duplicates skipped ({len(preview['duplicate_rows'])})"):
                            st.dataframe(pd.DataFrame(preview["duplicate_rows"]), width="stretch", hide_index=True)
                    if preview["invalid_rows"]:
                        with st.expander(f"Invalid rows skipped ({len(preview['invalid_rows'])})"):
                            st.dataframe(pd.DataFrame(preview["invalid_rows"]), width="stretch", hide_index=True)

                    save_bottom_clicked = False
                    if preview["valid_rows"]:
                        save_bottom_clicked = st.button(
                            f"Confirm & Save {len(preview['valid_rows'])} Contact(s)",
                            type="primary",
                            key="btn_confirm_import_bottom",
                        )

                    if save_top_clicked or save_bottom_clicked:
                        default_res = get_default_resume_info(config, db)
                        res = db.bulk_insert_contacts(
                            preview["valid_rows"], default_resume=default_res
                        )
                        db.sync_contacts_csv(config.contacts_dir / "hr_contacts.csv")
                        st.session_state.pop("_import_cache_key", None)
                        st.session_state.pop("_import_cache_df", None)
                        st.session_state["contacts_panel"] = "directory"
                        def_note = (
                            f" Auto-assigned default resume `{default_res['filename']}`."
                            if default_res and res["inserted"] > 0
                            else ""
                        )
                        st.session_state["_contacts_saved_banner"] = (
                            f"✅ Permanently saved **{res['inserted']}** new contact(s) into SQLite "
                            f"(skipped {res['skipped']} duplicate/invalid).{def_note}"
                        )
                        st.rerun()
                except Exception as exc:
                    st.error(f"Import failed: {exc}")

    if not all_contacts:
        render_empty_state(
            "users",
            "No HR contacts yet",
            "Click 'Add Contact' or 'Import CSV' above to build your contact list.",
        )
        return

    # ------------------------------------------------------------------
    # Search, Filter & Sort Bar
    # ------------------------------------------------------------------
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns([2.2, 1.2, 1.3, 1.1])
        search_q = f1.text_input(
            "Search", placeholder="Search company or HR email…", label_visibility="collapsed", key="crm_search"
        )
        companies = ["All Companies"] + db.get_distinct_companies()
        filter_co = f2.selectbox("Company", companies, label_visibility="collapsed", key="crm_filter_co")
        filter_st = f3.selectbox(
            "Status",
            ["All Statuses", "Not Sent", "Already Sent", "Missing PDF", "Failed", "Blocked"],
            label_visibility="collapsed",
            key="crm_filter_st",
        )
        sort_by = f4.selectbox(
            "Sort", ["Newest Added", "Company A–Z", "Company Z–A", "Last Contacted"], label_visibility="collapsed", key="crm_sort"
        )

    enriched = []
    for c in db.get_contacts(search=search_q):
        if filter_co != "All Companies" and c["company_name"] != filter_co:
            continue
        pdf_info = resolve_strict_contact_pdf(config, c)
        is_sent = db.has_been_sent(c["email"], contact_id=c["id"])
        badge = _contact_send_badge(db, c, pdf_info)
        if filter_st == "Not Sent" and is_sent:
            continue
        if filter_st == "Already Sent" and not is_sent:
            continue
        if filter_st == "Missing PDF" and (pdf_info["valid"] or is_sent):
            continue
        if filter_st == "Failed" and c["status"] != "Failed":
            continue
        if filter_st == "Blocked" and not c.get("is_blocked"):
            continue
        enriched.append((c, pdf_info, is_sent, badge))

    if sort_by == "Company A–Z":
        enriched.sort(key=lambda x: x[0]["company_name"].lower())
    elif sort_by == "Company Z–A":
        enriched.sort(key=lambda x: x[0]["company_name"].lower(), reverse=True)
    elif sort_by == "Last Contacted":
        enriched.sort(key=lambda x: x[0].get("last_contacted") or x[0].get("sent_at") or "", reverse=True)

    st.caption(f"Showing **{len(enriched)}** of **{len(all_contacts)}** contact(s).")

    if not enriched:
        st.info("No contacts match your current filters.")
        return

    # ------------------------------------------------------------------
    # Contact Directory Table / Responsive Mobile Cards + Select All
    # ------------------------------------------------------------------
    sel_bar1, sel_bar2, sel_bar3, sel_bar_view = st.columns([1, 1, 1.8, 1.2])
    if sel_bar1.button("Select All", width="stretch", key="crm_select_all"):
        st.session_state["crm_selected_all"] = True
        st.session_state["crm_card_sel_ids"] = [c["id"] for c, _, _, _ in enriched]
        st.session_state["crm_table_ver"] = st.session_state.get("crm_table_ver", 0) + 1
        st.rerun()
    if sel_bar2.button("Deselect All", width="stretch", key="crm_deselect_all"):
        st.session_state["crm_selected_all"] = False
        st.session_state["crm_card_sel_ids"] = []
        st.session_state["crm_table_ver"] = st.session_state.get("crm_table_ver", 0) + 1
        st.rerun()
    view_mode = sel_bar_view.segmented_control(
        "View",
        options=["Table", "Cards"],
        default="Table",
        label_visibility="collapsed",
        key="crm_view_mode",
    ) or "Table"
    default_sel_flag = bool(st.session_state.get("crm_selected_all", False))
    table_ver = st.session_state.get("crm_table_ver", 0)

    if view_mode == "Cards":
        card_selected = []
        for c, pdf_info, is_sent, badge in enriched:
            badge_cls = "hc-pill-sent" if is_sent else ("hc-pill-failed" if c["status"] == "Failed" or c.get("is_blocked") else ("hc-pill-draft" if not pdf_info["valid"] else "hc-pill-pending"))
            pdf_text = f"{pdf_info['filename']} ({pdf_info['size_bytes'] / 1024:.0f} KB)" if pdf_info["valid"] else "Missing PDF"
            with st.container(border=True):
                cc1, cc2 = st.columns([3, 1])
                checked = cc1.checkbox(
                    f"**{c['company_name']}** — {c['email']}",
                    value=(c["id"] in set(st.session_state.get("crm_card_sel_ids", []))) or default_sel_flag,
                    key=f"cc_chk_{c['id']}_{table_ver}",
                )
                if checked:
                    card_selected.append(c["id"])
                cc2.markdown(f'<span class="hc-pill {badge_cls}">{badge[:16]}</span>', unsafe_allow_html=True)
                st.caption(f"PDF: **{pdf_text}** · Role: {c.get('job_role') or '—'}")
                cb1, cb2, cb3 = st.columns(3)
                if cb1.button("Compose", key=f"card_comp_{c['id']}", disabled=is_sent, width="stretch"):
                    st.session_state["composer_selected_ids"] = [c["id"]]
                    st.session_state["preview_contact_id"] = c["id"]
                    st.session_state["active_page"] = "Email Composer"
                    st.rerun()
                if pdf_info["valid"] and pdf_info["path"]:
                    cb2.download_button(
                        "View PDF",
                        data=pdf_info["path"].read_bytes(),
                        file_name=pdf_info["filename"],
                        mime="application/pdf",
                        key=f"card_dl_{c['id']}",
                        width="stretch",
                    )
                else:
                    cb2.caption("Upload below")
                if cb3.button("Edit / PDF", key=f"card_ed_{c['id']}", width="stretch"):
                    st.session_state["crm_detail_focus"] = c["id"]
        selected_ids = card_selected
        st.session_state["crm_card_sel_ids"] = card_selected
    else:
        table_rows = []
        for c, pdf_info, is_sent, badge in enriched:
            pdf_col = (
                f"{pdf_info['filename']} ({pdf_info['size_bytes'] / 1024:.0f} KB)"
                if pdf_info["valid"]
                else "⚠ Missing PDF"
            )
            uploaded_col = (pdf_info.get("uploaded_at") or c.get("resume_uploaded_at") or "—")[:16].replace("T", " ")
            table_rows.append(
                {
                    "Select": default_sel_flag,
                    "ID": c["id"],
                    "Logo": initials_from_name(c["company_name"]),
                    "Company": c["company_name"],
                    "HR Email": c["email"],
                    "Job Role": c.get("job_role") or "—",
                    "Assigned PDF": pdf_col,
                    "PDF Uploaded": uploaded_col if pdf_info["valid"] else "—",
                    "Sending Status": badge,
                }
            )

        edited = st.data_editor(
            pd.DataFrame(table_rows),
            width="stretch",
            hide_index=True,
            disabled=["ID", "Logo", "Company", "HR Email", "Job Role", "Assigned PDF", "PDF Uploaded", "Sending Status"],
            column_config={
                "Select": st.column_config.CheckboxColumn("✓", width="small"),
                "ID": st.column_config.NumberColumn("ID", width="small"),
                "Logo": st.column_config.TextColumn("", width="small"),
            },
            key=f"crm_contacts_table_{table_ver}",
        )
        selected_ids = edited.loc[edited["Select"] == True, "ID"].astype(int).tolist()  # noqa: E712

    sel_bar3.caption(f"**{len(selected_ids)}** of **{len(enriched)}** contact(s) selected.")

    # ------------------------------------------------------------------
    # Assign Resume to Multiple HR Contacts (Upload PDF / Library + Default!)
    # ------------------------------------------------------------------
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Assign Resume to Multiple HR Contacts</div>'
            '<div class="hc-card-sub">Upload one PDF (or pick from Resume Library) and assign it to selected contacts. '
            'Existing PDF assignments are preserved unless you explicitly confirm replacing them.</div>',
            unsafe_allow_html=True,
        )
        mr1, mr2 = st.columns([1.4, 1.4])
        bulk_upload = mr1.file_uploader(
            "Upload one PDF resume to assign",
            type=["pdf"],
            key="bulk_assign_pdf_upload",
        )
        lib_choices = ["— Choose from Resume Library —"] + [
            f"{r['display_name']} ({r['filename']})" for r in library_resumes
        ]
        pick_bulk_lib = mr2.selectbox(
            "Or choose an existing PDF from Resume Library",
            lib_choices,
            key="bulk_assign_lib_pick",
        )

        mr3, mr4, mr5 = st.columns([1.3, 1.3, 1.2])
        set_default_chk = mr3.checkbox(
            "Set as Default Resume",
            value=False,
            help="When enabled, newly imported HR contacts automatically receive this resume.",
            key="bulk_set_default_chk",
        )
        assign_clicked = mr4.button(
            f"Assign Resume to Selected ({len(selected_ids)})",
            type="primary",
            disabled=len(selected_ids) == 0,
            width="stretch",
            key="btn_bulk_assign_resume",
        )
        if mr5.button("Clear Selection", disabled=len(selected_ids) == 0, width="stretch"):
            st.session_state["crm_selected_all"] = False
            st.session_state["crm_table_ver"] = table_ver + 1
            st.rerun()

        if assign_clicked:
            stored_path = ""
            filename = ""
            file_size = 0
            sha_prefix = ""
            try:
                if bulk_upload is not None:
                    raw = bulk_upload.getvalue()
                    if not bulk_upload.name.lower().endswith(".pdf") or not raw.startswith(b"%PDF-"):
                        raise ValueError("Only genuine PDF files (.pdf) are allowed.")
                    lib_id = save_library_resume(
                        config=config,
                        db=db,
                        raw_bytes=raw,
                        original_filename=bulk_upload.name,
                        display_name=bulk_upload.name.rsplit(".", 1)[0].replace("_", " "),
                        category="General",
                        set_as_default=set_default_chk,
                    )
                    entry = db.get_library_resume_by_id(lib_id)
                    stored_path = entry["stored_path"]
                    filename = entry["filename"]
                    file_size = int(entry["file_size"])
                    sha_prefix = entry["sha256_prefix"]
                elif pick_bulk_lib != "— Choose from Resume Library —":
                    entry = library_resumes[lib_choices.index(pick_bulk_lib) - 1]
                    stored_path = entry["stored_path"]
                    filename = entry["filename"]
                    file_size = int(entry["file_size"])
                    sha_prefix = entry.get("sha256_prefix", "")
                    if set_default_chk:
                        db.set_default_library_resume(entry["id"])
                else:
                    raise ValueError("Please upload a PDF file or pick one from Resume Library first.")

                # Check which selected contacts already have an assigned PDF
                already_assigned_ids = []
                unassigned_ids = []
                for cid in selected_ids:
                    c_row = db.get_contact_by_id(cid)
                    if c_row and (c_row.get("resume_path") or "").strip():
                        already_assigned_ids.append(cid)
                    else:
                        unassigned_ids.append(cid)

                if already_assigned_ids:
                    _confirm_bulk_resume_dialog(
                        config=config,
                        db=db,
                        selected_ids=selected_ids,
                        already_assigned_ids=already_assigned_ids,
                        unassigned_ids=unassigned_ids,
                        stored_path=stored_path,
                        filename=filename,
                        file_size=file_size,
                        sha256_prefix=sha_prefix,
                        set_as_default=set_default_chk,
                    )
                else:
                    updated = db.bulk_assign_resume(
                        selected_ids,
                        stored_path,
                        filename,
                        resume_size=file_size,
                        sha256_prefix=sha_prefix,
                        only_unassigned=False,
                    )
                    if set_as_default:
                        update_env_values({"DEFAULT_RESUME_FILENAME": filename})
                    st.session_state["_contacts_saved_banner"] = (
                        f"✅ Assigned `{filename}` to **{updated}** contact(s)!"
                        + (" Also set as Default Resume for future imports." if set_default_chk else "")
                    )
                    st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        if selected_ids:
            b1, b2, b3 = st.columns(3)
            if b1.button("Send Selected in Send Center", width="stretch"):
                st.session_state["sc_preselected_ids"] = selected_ids
                st.session_state["active_page"] = "Send Center"
                st.rerun()
            if b2.button("Block / Opt Out Selected", width="stretch"):
                for cid in selected_ids:
                    db.set_contact_blocked(cid, True)
                st.warning(f"Marked {len(selected_ids)} contact(s) as blocked.")
                st.rerun()
            if b3.button("Delete Selected", width="stretch"):
                deleted = db.bulk_delete_contacts(selected_ids)
                db.sync_contacts_csv(config.contacts_dir / "hr_contacts.csv")
                st.success(f"Deleted {deleted} contact(s). Permanent sent history preserved.")
                st.rerun()

    # ------------------------------------------------------------------
    # Per-Contact Details & Dedicated Individual PDF Upload Panel
    # ------------------------------------------------------------------
    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Contact Details & Individual PDF Resume Manager</div>'
            '<div class="hc-card-sub">Upload, view, download, replace, or remove a dedicated resume PDF for any HR contact.</div>',
            unsafe_allow_html=True,
        )
        opts = {
            f"#{c['id']} · {c['company_name']} — {c['email']} [{badge}]": (c, pdf_info, is_sent, badge)
            for c, pdf_info, is_sent, badge in enriched
        }
        chosen_lbl = st.selectbox("Select HR contact", list(opts.keys()), key="crm_detail_select")
        contact, pdf_info, is_sent, badge = opts[chosen_lbl]

        left_col, right_col = st.columns([1.15, 1], gap="medium")

        with left_col:
            if is_sent:
                st.success(
                    f"**Already Sent – Duplicate Sending Blocked** · Sent at `{contact.get('sent_at') or 'recorded'}` · "
                    f"Message ID: `{contact.get('gmail_message_id') or 'N/A'}`"
                )
            with st.form(f"crm_edit_form_{contact['id']}"):
                ec1, ec2 = st.columns(2)
                e_company = ec1.text_input("Company Name", value=contact["company_name"])
                e_hr_name = ec2.text_input("HR Name", value=contact.get("hr_name") or "")
                e_email = st.text_input("HR Email Address", value=contact["email"])
                ec3, ec4 = st.columns(2)
                e_web = ec3.text_input("Company Website", value=contact.get("company_website") or "")
                e_role = ec4.text_input("Job Role", value=contact.get("job_role") or "")
                e_notes = st.text_area("Notes", value=contact.get("notes") or "", height=68)

                if st.form_submit_button("Save Contact Details", type="primary", disabled=is_sent, width="stretch"):
                    try:
                        db.update_contact(
                            contact["id"],
                            e_company,
                            e_email,
                            hr_name=e_hr_name,
                            company_website=e_web,
                            job_role=e_role,
                            notes=e_notes,
                        )
                        db.sync_contacts_csv(config.contacts_dir / "hr_contacts.csv")
                        st.success("Contact updated.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

            ac1, ac2, ac3 = st.columns(3)
            if ac1.button("Compose Email", disabled=is_sent, width="stretch", key=f"c_comp_{contact['id']}"):
                st.session_state["composer_selected_ids"] = [contact["id"]]
                st.session_state["preview_contact_id"] = contact["id"]
                st.session_state["active_page"] = "Email Composer"
                st.rerun()
            blk_label = "Unblock" if contact.get("is_blocked") else "Block / Opt Out"
            if ac2.button(blk_label, disabled=is_sent, width="stretch", key=f"c_blk_{contact['id']}"):
                db.set_contact_blocked(contact["id"], not bool(contact.get("is_blocked")))
                st.rerun()
            if ac3.button("Preview Email", disabled=is_sent, width="stretch", key=f"c_prev_{contact['id']}"):
                st.session_state["preview_contact_id"] = contact["id"]
                st.session_state["active_page"] = "Email Preview"
                st.rerun()

        with right_col:
            st.markdown("**Assigned Resume PDF**")
            if pdf_info["valid"] and pdf_info["path"]:
                up_date = (pdf_info.get("uploaded_at") or contact.get("resume_uploaded_at") or "—")[:19].replace("T", " ")
                st.markdown(
                    f'<div style="background:#F0EDFF;border:1px solid #DDD6FE;border-radius:10px;padding:10px 12px;margin-bottom:8px;">'
                    f'<div style="font-size:13px;font-weight:700;color:#4338CA;">{pdf_info["filename"]}</div>'
                    f'<div style="font-size:11.5px;color:#64748B;margin-top:2px;">'
                    f'{pdf_info["size_bytes"] / 1024:.1f} KB · Uploaded: {up_date} · SHA-256 {pdf_info["digest"]}</div></div>',
                    unsafe_allow_html=True,
                )
                vc1, vc2 = st.columns(2)
                if vc1.button("View / Preview PDF", width="stretch", key=f"v_pdf_{contact['id']}"):
                    st.session_state[f"show_pdf_{contact['id']}"] = not st.session_state.get(
                        f"show_pdf_{contact['id']}", False
                    )
                vc2.download_button(
                    "Download PDF",
                    data=pdf_info["path"].read_bytes(),
                    file_name=pdf_info["filename"],
                    mime="application/pdf",
                    width="stretch",
                    key=f"dl_pdf_{contact['id']}",
                )
                if st.session_state.get(f"show_pdf_{contact['id']}", False):
                    render_pdf_preview(pdf_info["path"], height=330)
            else:
                st.warning("⚠ Missing PDF — This contact will NOT be sent until a PDF resume is uploaded or assigned.")

            if not is_sent:
                up = st.file_uploader(
                    "Upload / Replace PDF for this Contact",
                    type=["pdf"],
                    key=f"up_ind_pdf_{contact['id']}",
                )
                uc1, uc2 = st.columns(2)
                if up is not None and uc1.button(
                    "Upload PDF",
                    type="primary",
                    width="stretch",
                    key=f"btn_save_ind_{contact['id']}",
                ):
                    try:
                        _, saved_name = save_contact_custom_resume(
                            config, db, contact["id"], up.getvalue(), up.name
                        )
                        st.success(f"Assigned `{saved_name}` to {contact['company_name']}.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                if contact.get("resume_path") and uc2.button(
                    "Remove PDF",
                    width="stretch",
                    key=f"btn_rm_ind_{contact['id']}",
                ):
                    remove_contact_custom_resume(config, db, contact["id"])
                    st.info("Removed assigned PDF.")
                    st.rerun()

                if library_resumes:
                    lib_opts = [f"{r['display_name']} ({r['filename']})" for r in library_resumes]
                    lc1, lc2 = st.columns([2.2, 1])
                    picked = lc1.selectbox(
                        "Assign from library", lib_opts, label_visibility="collapsed", key=f"lib_pk_{contact['id']}"
                    )
                    if lc2.button("Assign", width="stretch", key=f"lib_as_{contact['id']}"):
                        entry = library_resumes[lib_opts.index(picked)]
                        db.set_contact_resume(
                            contact["id"],
                            entry["stored_path"],
                            entry["filename"],
                            resume_size=int(entry["file_size"]),
                            resume_uploaded_at=entry["updated_at"],
                            sha256_prefix=entry.get("sha256_prefix", ""),
                        )
                        st.success(f"Assigned `{entry['filename']}`.")
                        st.rerun()
