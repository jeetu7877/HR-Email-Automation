"""Sent Emails permanent delivery ledger backed by email_send_history."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config import AppConfig
from database import EmailDatabase
from resume_manager import locate_historical_attachment
from ui.components import (
    render_empty_state,
    render_gmail_preview_card,
    render_page_header,
    render_pdf_preview,
)


def _status_badge_text(status: str) -> str:
    if status == "Sent":
        return "Successfully Sent"
    if status == "Failed":
        return "Failed – Retry Available"
    return "Not Sent"


def render_sent_emails_page(config: AppConfig, db: EmailDatabase) -> None:
    render_page_header(
        title="Sent Emails",
        subtitle="Permanent SQLite delivery history. Records stay intact across edits, re-imports, and restarts.",
        right_badge_html='<span class="hc-pill hc-pill-sent">Permanent Ledger</span>',
    )

    with st.container(border=True):
        f1, f2, f3, f4, f5 = st.columns([2, 1, 1, 1, 1])
        search = f1.text_input("Search", placeholder="Company, HR email, or subject…", label_visibility="collapsed")
        status_filter = f2.selectbox("Status", ["All", "Sent", "Failed"], label_visibility="collapsed")
        date_from = f3.date_input("From date", value=None, label_visibility="collapsed")
        date_to = f4.date_input("To date", value=None, label_visibility="collapsed")
        include_test = f5.checkbox("Include tests", value=False)

    history = db.get_permanent_send_history(
        search=search,
        status_filter=status_filter,
        date_from=str(date_from) if date_from else "",
        date_to=str(date_to) if date_to else "",
        include_test=include_test,
    )

    view_cols = st.columns([2, 1])
    view_cols[0].download_button(
        "Export Excel Status Report (.xlsx)",
        data=db.export_status_report_bytes(),
        file_name="hr_connect_ai_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    se_view = view_cols[1].segmented_control(
        "Display",
        options=["Table", "Cards"],
        default="Cards",
        label_visibility="collapsed",
        key="sent_emails_view",
    ) or "Cards"

    if not history:
        render_empty_state(
            "mail-check",
            "No delivery history found",
            "Live sends and failures recorded by Gmail API will appear here permanently.",
        )
        return

    if se_view == "Cards":
        for r in history[:25]:
            badge_cls = "hc-pill-sent" if r["sent_status"] == "Sent" else "hc-pill-failed"
            with st.container(border=True):
                st.markdown(
                    f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">'
                    f'<div><strong style="font-size:14px;color:#111827;">{r["company_name"] or "—"}</strong>'
                    f'<div style="font-size:12.5px;color:#64748B;">{r["normalized_email"]}</div></div>'
                    f'<span class="hc-pill {badge_cls}">{_status_badge_text(r["sent_status"])}</span></div>'
                    f'<div style="font-size:13px;color:#334155;margin-top:6px;">{r["subject"]}</div>'
                    f'<div style="font-size:11.5px;color:#64748B;margin-top:4px;">'
                    f'{str(r["sent_timestamp"]).replace("T", " ")[:19]} · PDF: {r["resume_filename"] or "—"}</div>',
                    unsafe_allow_html=True,
                )
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": r["id"],
                        "Company": r["company_name"] or "—",
                        "HR Email": r["normalized_email"],
                        "Subject": r["subject"],
                        "Resume Attached": r["resume_filename"] or "—",
                        "Date and Time": str(r["sent_timestamp"]).replace("T", " ")[:19],
                        "Gmail Message ID": r["gmail_message_id"] or "—",
                        "Sending Status": _status_badge_text(r["sent_status"]),
                        "Details": r["error_details"] or "OK",
                    }
                    for r in history
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    options = {
        f"#{r['id']} · {r['company_name']} <{r['normalized_email']}> · {_status_badge_text(r['sent_status'])}": r
        for r in history
    }
    chosen_key = st.selectbox("View Email Snapshot", list(options.keys()))
    record = options[chosen_key]

    attach_path = locate_historical_attachment(
        config.resumes_dir,
        stored_path=record.get("resume_path") or "",
        filename=record.get("resume_filename") or "",
    )

    render_gmail_preview_card(
        subject=record["subject"],
        sender_name=config.sender_name,
        sender_email=config.sender_email or "Authorized Gmail",
        recipient_company=record["company_name"] or "Recipient",
        recipient_email=record["normalized_email"],
        body_text=record.get("body") or "(Original body not recorded.)",
        body_html=record.get("body_html") or "",
        resume_path=attach_path,
        resume_filename_override=record.get("resume_filename") or "",
        status_label=record["sent_status"],
        sent_at=str(record["sent_timestamp"]).replace("T", " ")[:19],
    )

    if record["sent_status"] == "Failed" and record.get("contact_id"):
        if st.button("Move Failed Contact Back to Draft for Retry", type="primary"):
            db.reset_failed_contact_to_draft(record["contact_id"])
            st.success("Moved back to Draft. Review and send again from Send Center.")
            st.rerun()

    t1, t2 = st.tabs(["View / Download Attachment", "Copy Exact Email Content"])
    with t1:
        if attach_path and attach_path.exists():
            st.download_button(
                f"Download Attachment ({record.get('resume_filename') or attach_path.name})",
                data=attach_path.read_bytes(),
                file_name=record.get("resume_filename") or attach_path.name,
                mime="application/pdf",
                type="primary",
            )
            render_pdf_preview(attach_path, height=380)
        else:
            st.info(f"Attachment `{record.get('resume_filename') or 'N/A'}` not found on disk.")
    with t2:
        copy_text = f"To: {record['normalized_email']}\nSubject: {record['subject']}\n\n{record.get('body') or ''}"
        st.code(copy_text, language="text")
