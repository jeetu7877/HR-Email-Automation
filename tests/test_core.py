"""Automated tests for HR Email Automation core logic (no real emails sent)."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config import DEFAULT_SUBJECT, load_config
from database import EmailDatabase, validate_email_address, validate_profile_url
from email_sender import (
    build_mime_message,
    build_personalized_body,
    send_single_email,
    validate_resume_pdf,
)
from gmail_auth import get_auth_status


def _make_fake_http_error(status: int, reason: str, message: str = "error") -> HttpError:
    resp = Response({"status": str(status)})
    body = json.dumps({"error": {"message": message, "errors": [{"reason": reason}]}}).encode()
    return HttpError(resp, body)


def _create_valid_pdf(path: Path) -> bytes:
    content = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
    path.write_bytes(content)
    return content


def test_exact_subject_constant():
    assert (
        DEFAULT_SUBJECT
        == "Application for Software Engineering Internship – Jeetu Yadav | NIT Jalandhar"
    )


def test_email_and_url_validation():
    ok, norm, _ = validate_email_address("  HR.Team@Example.COM ")
    assert ok and norm == "hr.team@example.com"

    ok, _, _ = validate_email_address("not-an-email")
    assert not ok

    ok, _ = validate_profile_url("https://www.linkedin.com/in/jeetu-yadav", ("linkedin.com",))
    assert ok
    ok, _ = validate_profile_url("https://github.com/YOUR_HANDLE", ("github.com",))
    assert not ok
    ok, _ = validate_profile_url("http://leetcode.com/u/test", ("leetcode.com",))
    assert not ok
    ok, _ = validate_profile_url("https://github.com/", ("github.com",))
    assert not ok


def test_import_dedup_crud_approval_and_excel_export(tmp_path: Path):
    db = EmailDatabase(tmp_path / "test.db")
    df = pd.DataFrame(
        [
            {"Company Name": "Acme Corp", "HR Email ID": "HR@Acme.com"},
            {"Company Name": "Acme Dup", "HR Email ID": "hr@acme.com"},
            {"Company Name": "Bad Co", "HR Email ID": "bad-email"},
            {"Company Name": "=EvilCorp", "HR Email ID": "safe@evilcorp.com"},
        ]
    )
    preview = db.preview_import_dataframe(df)
    assert len(preview["valid_rows"]) == 2
    assert len(preview["duplicate_rows"]) == 1
    assert len(preview["invalid_rows"]) == 1

    res = db.bulk_insert_contacts(preview["valid_rows"])
    assert res["inserted"] == 2

    # Second import preview detects existing DB duplicates
    preview2 = db.preview_import_dataframe(df)
    assert len(preview2["valid_rows"]) == 0
    assert len(preview2["duplicate_rows"]) == 3

    # Test mode gate starts locked
    assert not db.get_test_verification_status()["verified"]
    db.record_test_send_success("me@gmail.com", "msg-test-1")
    assert db.get_test_verification_status()["verified"]

    contacts = db.get_contacts()
    acme_id = contacts[0]["id"]
    db.save_draft_and_approval(acme_id, DEFAULT_SUBJECT, "Hello Acme", "resume.pdf", True)
    assert db.get_contact_by_id(acme_id)["approved"] == 1

    # Editing recipient email revokes approval
    db.update_contact(acme_id, "Acme Corp", "recruiter@acme.com")
    assert db.get_contact_by_id(acme_id)["approved"] == 0

    # Mark sent and verify duplicate prevention
    db.mark_send_result(
        contact_id=acme_id,
        company_name="Acme Corp",
        recipient_email="recruiter@acme.com",
        subject=DEFAULT_SUBJECT,
        resume_filename="resume.pdf",
        send_mode="live",
        success=True,
        gmail_message_id="gmail-123",
    )
    assert db.has_been_sent("RECRUITER@ACME.COM")
    assert db.get_live_sent_today_count() == 1

    # Metrics check
    metrics = db.get_dashboard_metrics()
    assert metrics["total"] == 2
    assert metrics["sent"] == 1
    assert metrics["remaining"] == 1

    # Excel export is valid and neutralizes formula injection
    xlsx_bytes = db.export_status_report_bytes()
    exported_df = pd.read_excel(io.BytesIO(xlsx_bytes), sheet_name="HR Email Status")
    assert "=EvilCorp" not in exported_df["Company Name"].tolist()
    assert "'=EvilCorp" in exported_df["Company Name"].tolist()


def test_mime_builder_preserves_pdf_and_has_no_cc_bcc(tmp_path: Path):
    pdf_path = tmp_path / "Jeetu_Yadav_Resume.pdf"
    original_bytes = _create_valid_pdf(pdf_path)

    ok, err, size, digest = validate_resume_pdf(pdf_path)
    assert ok and err == "" and size == len(original_bytes) and len(digest) == 12

    body = build_personalized_body(
        company_name="Alpha Soft",
        sender_name="Jeetu Yadav",
        sender_institution="NIT Jalandhar",
        linkedin_url="https://www.linkedin.com/in/jeetu",
        github_url="https://github.com/jeetu",
        leetcode_url="https://leetcode.com/u/jeetu",
    )
    assert "Dear Hiring Team at Alpha Soft," in body
    assert "https://www.linkedin.com/in/jeetu" in body
    assert "https://github.com/jeetu" in body
    assert "https://leetcode.com/u/jeetu" in body

    msg = build_mime_message(
        to_email="hr@alphasoft.example",
        subject=DEFAULT_SUBJECT,
        body=body,
        resume_path=pdf_path,
        from_email="sender@example.com",
    )
    assert msg["To"] == "hr@alphasoft.example"
    assert msg["Cc"] is None
    assert msg["Bcc"] is None
    attachments = list(msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "Jeetu_Yadav_Resume.pdf"
    assert attachments[0].get_payload(decode=True) == original_bytes


def test_send_retry_and_hard_quota_stop(tmp_path: Path):
    pdf_path = tmp_path / "Jeetu_Yadav_Resume.pdf"
    _create_valid_pdf(pdf_path)

    # Transient 429 succeeds on retry 2
    svc_retry = MagicMock()
    svc_retry.users().messages().send().execute.side_effect = [
        _make_fake_http_error(429, "rateLimitExceeded", "Too many requests"),
        {"id": "ok-after-retry"},
    ]
    out_retry = send_single_email(
        gmail_service=svc_retry,
        to_email="hr@example.com",
        subject=DEFAULT_SUBJECT,
        body="Hello",
        resume_path=pdf_path,
        max_retries=2,
        sleep_fn=lambda _: None,
    )
    assert out_retry.success and out_retry.attempts == 2 and out_retry.message_id == "ok-after-retry"

    # Hard daily quota stops immediately on attempt 1
    svc_quota = MagicMock()
    svc_quota.users().messages().send().execute.side_effect = [
        _make_fake_http_error(403, "dailyLimitExceeded", "Daily limit exceeded"),
    ]
    out_quota = send_single_email(
        gmail_service=svc_quota,
        to_email="hr@example.com",
        subject=DEFAULT_SUBJECT,
        body="Hello",
        resume_path=pdf_path,
        max_retries=3,
        sleep_fn=lambda _: None,
    )
    assert not out_quota.success and out_quota.quota_exhausted and out_quota.attempts == 1


def test_auth_status_safe_without_secrets(tmp_path: Path):
    status = get_auth_status(tmp_path / "credentials.json", tmp_path / "token.json")
    assert status["has_client_file"] is False
    assert status["authenticated"] is False
    assert "token" not in json.dumps(status).lower() or "has_token_file" in status


def test_config_initializes_real_project_paths():
    cfg = load_config()
    assert cfg.database_path.parent.exists()
    assert cfg.contacts_dir.exists()
    assert cfg.resumes_dir.exists()


def test_templates_sent_snapshots_and_analytics(tmp_path: Path):
    db = EmailDatabase(tmp_path / "snapshots.db")
    tpl_id = db.save_email_template(
        name="Custom Internship",
        subject="Custom Subject",
        body="Hi {company_name}, I am {sender_name}.",
        is_default=True,
    )
    assert tpl_id > 0
    assert db.get_default_template()["name"] == "Custom Internship"

    cid = db.add_contact("Beta Corp", "hr@beta.example")
    db.save_draft_and_approval(
        cid,
        subject="Exact Sent Subject",
        body="Exact sent body v1 for Beta Corp",
        body_html="<p>Exact sent body v1</p>",
        resume_filename="Jeetu_Yadav_Resume.pdf",
        approved=True,
    )
    db.mark_send_result(
        contact_id=cid,
        company_name="Beta Corp",
        recipient_email="hr@beta.example",
        subject="Exact Sent Subject",
        body="Exact sent body v1 for Beta Corp",
        body_html="<p>Exact sent body v1</p>",
        resume_filename="Jeetu_Yadav_Resume.pdf",
        send_mode="live",
        success=True,
        gmail_message_id="msg-beta-1",
    )

    history = db.get_sent_email_history(search="Beta")
    assert len(history) == 1
    assert history[0]["subject"] == "Exact Sent Subject"
    assert history[0]["body"] == "Exact sent body v1 for Beta Corp"

    analytics = db.get_analytics_data()
    assert analytics["metrics"]["sent"] == 1
    assert len(analytics["daily_activity"]) == 1
    assert analytics["company_breakdown"][0]["company_name"] == "Beta Corp"


def test_rich_html_mime_and_xss_escaping(tmp_path: Path):
    from email_sender import render_body_to_safe_html, strip_basic_markdown

    raw = "Hello **Team** at <script>alert(1)</script>\n- Point *one*\n- [GitHub](https://github.com/jeetu)"
    safe_html = render_body_to_safe_html(raw)
    assert "<script>" not in safe_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in safe_html
    assert "<strong>Team</strong>" in safe_html
    assert "<em>one</em>" in safe_html
    assert 'href="https://github.com/jeetu"' in safe_html
    assert strip_basic_markdown("**Bold** *Ital*") == "Bold Ital"

    pdf_path = tmp_path / "resume.pdf"
    _create_valid_pdf(pdf_path)
    msg = build_mime_message(
        to_email="hr@example.com",
        subject=DEFAULT_SUBJECT,
        body=raw,
        body_html=safe_html,
        resume_path=pdf_path,
    )
    assert msg.is_multipart()
    assert msg["Cc"] is None and msg["Bcc"] is None
    assert len(list(msg.iter_attachments())) == 1


def test_individual_resumes_library_fallback_and_traversal(tmp_path: Path):
    import dataclasses
    from config import load_config
    from resume_manager import (
        delete_library_resume,
        locate_historical_attachment,
        remove_contact_custom_resume,
        resolve_contact_resume,
        safe_resolve_resume_path,
        sanitize_pdf_filename,
        save_contact_custom_resume,
        save_library_resume,
    )

    resumes_dir = tmp_path / "resumes"
    resumes_dir.mkdir()
    cfg = dataclasses.replace(
        load_config(),
        resumes_dir=resumes_dir,
        database_path=tmp_path / "res.db",
        default_resume_filename="Default_General.pdf",
    )
    db = EmailDatabase(cfg.database_path)

    # Path traversal protection
    assert sanitize_pdf_filename("../../evil/secret.pdf") == "secret.pdf"
    assert safe_resolve_resume_path(resumes_dir, "../credentials.json") is None

    # Add two HR contacts with recruiter metadata
    c_ibm = db.add_contact("IBM", "recruiter@ibm.example", hr_name="Asha", notes="Backend role")
    c_cog = db.add_contact("Cognizant", "hr@cognizant.example", hr_name="Raj")

    # Initially no resume at all
    assert resolve_contact_resume(cfg, db, db.get_contact_by_id(c_ibm))["badge"] == "No Resume"

    # Reject fake non-PDF upload
    with pytest.raises(ValueError, match="genuine PDF"):
        save_contact_custom_resume(cfg, db, c_ibm, b"not a pdf", "fake.pdf")

    # Save default resume into Resume Library
    default_bytes = b"%PDF-1.4\n%DEFAULT\n%%EOF\n"
    lib_id = save_library_resume(
        cfg, db, default_bytes, "Jeetu_Yadav_General.pdf", "General Resume", "General", set_as_default=True
    )
    assert lib_id > 0

    # Both contacts fall back to Default Resume
    r_cog = resolve_contact_resume(cfg, db, db.get_contact_by_id(c_cog))
    assert r_cog["badge"] == "Default Resume"
    assert r_cog["filename"] == "Jeetu_Yadav_General.pdf"

    # Upload custom PDF for IBM
    ibm_bytes = b"%PDF-1.4\n%IBM_CUSTOM\n%%EOF\n"
    rel_path, disp_name = save_contact_custom_resume(cfg, db, c_ibm, ibm_bytes, "Jeetu_Yadav_IBM.pdf")
    assert rel_path.startswith("contacts/") and disp_name == "Jeetu_Yadav_IBM.pdf"

    r_ibm = resolve_contact_resume(cfg, db, db.get_contact_by_id(c_ibm))
    assert r_ibm["badge"] == "Custom Resume"
    assert r_ibm["filename"] == "Jeetu_Yadav_IBM.pdf"
    assert r_ibm["path"].read_bytes() == ibm_bytes

    # MIME attachment uses clean display filename (without contact_id prefix!)
    msg = build_mime_message(
        to_email="recruiter@ibm.example",
        subject=DEFAULT_SUBJECT,
        body="Hello IBM",
        resume_path=r_ibm["path"],
        attachment_filename=r_ibm["filename"],
    )
    att = list(msg.iter_attachments())[0]
    assert att.get_filename() == "Jeetu_Yadav_IBM.pdf"
    assert att.get_payload(decode=True) == ibm_bytes

    # Replace custom PDF for IBM
    ibm_v2 = b"%PDF-1.4\n%IBM_V2\n%%EOF\n"
    save_contact_custom_resume(cfg, db, c_ibm, ibm_v2, "Jeetu_Yadav_IBM_v2.pdf")
    r_ibm_v2 = resolve_contact_resume(cfg, db, db.get_contact_by_id(c_ibm))
    assert r_ibm_v2["filename"] == "Jeetu_Yadav_IBM_v2.pdf"
    assert r_ibm_v2["path"].read_bytes() == ibm_v2

    # Historical attachment locator resolves stored path
    found = locate_historical_attachment(resumes_dir, stored_path=r_ibm_v2["stored_path"], filename=r_ibm_v2["filename"])
    assert found is not None and found.exists()

    # Remove custom PDF -> cleanly falls back to Default Resume
    remove_contact_custom_resume(cfg, db, c_ibm)
    r_fallback = resolve_contact_resume(cfg, db, db.get_contact_by_id(c_ibm))
    assert r_fallback["badge"] == "Default Resume"
    assert r_fallback["filename"] == "Jeetu_Yadav_General.pdf"

    # Bulk assign library resume & delete cleans up dangling refs
    backend_id = save_library_resume(
        cfg, db, b"%PDF-1.4\n%BE\n%%EOF\n", "Jeetu_Backend.pdf", "Backend", "Backend", set_as_default=False
    )
    entry = db.get_library_resume_by_id(backend_id)
    assert db.bulk_assign_resume([c_ibm, c_cog], entry["stored_path"], entry["filename"]) == 2
    assert resolve_contact_resume(cfg, db, db.get_contact_by_id(c_cog))["filename"] == "Jeetu_Backend.pdf"

    delete_library_resume(cfg, db, backend_id)
    assert resolve_contact_resume(cfg, db, db.get_contact_by_id(c_cog))["badge"] == "Default Resume"


def test_smart_bulk_permanent_duplicate_lock_and_restart(tmp_path: Path):
    import dataclasses
    from config import load_config
    from resume_manager import (
        classify_contacts_for_sending,
        resolve_strict_contact_pdf,
        save_contact_custom_resume,
    )

    db_path = tmp_path / "bulk.db"
    res_dir = tmp_path / "resumes"
    res_dir.mkdir()
    cfg = dataclasses.replace(load_config(), database_path=db_path, resumes_dir=res_dir)
    db = EmailDatabase(db_path)

    # 1. Add 3 HR contacts with individual PDFs + 1 missing PDF + 1 blocked
    c_cog = db.add_contact("Cognizant", "recruiter@cognizant.example", hr_name="A", company_website="https://cognizant.com", job_role="SWE Intern")
    c_ibm = db.add_contact("IBM", "hr@ibm.example", hr_name="B", job_role="Backend Intern")
    c_acc = db.add_contact("Accenture", "careers@accenture.example", hr_name="C")
    c_miss = db.add_contact("NoPdfCo", "nopdf@example.com")
    c_blk = db.add_contact("BlockedCo", "stop@example.com")
    db.set_contact_blocked(c_blk, True)

    save_contact_custom_resume(cfg, db, c_cog, b"%PDF-1.4\n%COG\n%%EOF\n", "Cognizant_Resume.pdf")
    save_contact_custom_resume(cfg, db, c_ibm, b"%PDF-1.4\n%IBM\n%%EOF\n", "IBM_Resume.pdf")
    save_contact_custom_resume(cfg, db, c_acc, b"%PDF-1.4\n%ACC\n%%EOF\n", "Accenture_Resume.pdf")
    save_contact_custom_resume(cfg, db, c_blk, b"%PDF-1.4\n%BLK\n%%EOF\n", "Blocked_Resume.pdf")

    # Verify strict individual PDF enforcement (no fallback!)
    assert resolve_strict_contact_pdf(cfg, db.get_contact_by_id(c_cog))["filename"] == "Cognizant_Resume.pdf"
    assert resolve_strict_contact_pdf(cfg, db.get_contact_by_id(c_ibm))["filename"] == "IBM_Resume.pdf"
    assert resolve_strict_contact_pdf(cfg, db.get_contact_by_id(c_acc))["filename"] == "Accenture_Resume.pdf"
    assert not resolve_strict_contact_pdf(cfg, db.get_contact_by_id(c_miss))["valid"]

    # Initial classification: 3 eligible, 1 missing PDF, 1 blocked
    s1 = classify_contacts_for_sending(cfg, db, db.get_contacts())
    assert len(s1["eligible"]) == 3
    assert len(s1["missing_pdf"]) == 1
    assert len(s1["blocked"]) == 1

    # 2. Acquire atomic send lock on Cognizant & verify concurrent lock is blocked
    ok_lock, err_lock = db.acquire_send_lock(c_cog)
    assert ok_lock and err_lock == ""
    ok_race, err_race = db.acquire_send_lock(c_cog)
    assert not ok_race and "currently being processed" in err_race

    # Record successful live send for Cognizant
    db.mark_send_result(
        contact_id=c_cog,
        company_name="Cognizant",
        recipient_email="RECRUITER@COGNIZANT.EXAMPLE",
        subject=DEFAULT_SUBJECT,
        body="Hello Cognizant",
        body_html="<p>Hello Cognizant</p>",
        resume_filename="Cognizant_Resume.pdf",
        resume_path="contacts/cognizant.pdf",
        send_mode="live",
        success=True,
        gmail_message_id="gmail-cog-1",
    )

    # 3. Verify Cognizant is permanently locked (case-insensitive!)
    assert db.has_been_sent("recruiter@cognizant.example")
    assert db.has_been_sent("RECRUITER@COGNIZANT.EXAMPLE", contact_id=c_cog)
    ok_dup, err_dup = db.acquire_send_lock(c_cog)
    assert not ok_dup and "Already Sent" in err_dup

    # 4. Send to All Unsent excludes Cognizant, Missing PDF, and Blocked -> only IBM & Accenture
    s2 = classify_contacts_for_sending(cfg, db, db.get_contacts())
    eligible_ids = {c["id"] for c in s2["eligible"]}
    assert eligible_ids == {c_ibm, c_acc}
    assert len(s2["already_sent"]) == 1

    # 5. Re-importing same CSV creates ZERO duplicates and preserves Sent history
    reimport_df = pd.DataFrame(
        [
            {"Company Name": "Cognizant", "HR Email ID": "RECRUITER@COGNIZANT.EXAMPLE"},
            {"Company Name": "IBM", "HR Email ID": "hr@ibm.example"},
        ]
    )
    prev = db.preview_import_dataframe(reimport_df)
    assert len(prev["valid_rows"]) == 0
    assert len(prev["duplicate_rows"]) == 2
    assert db.has_been_sent("recruiter@cognizant.example")

    # 6. Duplicate live Sent insert silently blocked by UNIQUE partial index
    db.mark_send_result(
        contact_id=c_cog,
        company_name="Cognizant",
        recipient_email="recruiter@cognizant.example",
        subject=DEFAULT_SUBJECT,
        resume_filename="Cognizant_Resume.pdf",
        send_mode="live",
        success=True,
        gmail_message_id="gmail-cog-dup",
    )
    hist_sent = db.get_permanent_send_history(status_filter="Sent")
    assert len(hist_sent) == 1
    assert hist_sent[0]["gmail_message_id"] == "gmail-cog-1"

    # 7. Failed email stays eligible for retry
    db.mark_send_result(
        contact_id=c_ibm,
        company_name="IBM",
        recipient_email="hr@ibm.example",
        subject=DEFAULT_SUBJECT,
        resume_filename="IBM_Resume.pdf",
        send_mode="live",
        success=False,
        error_message="HTTP 429 temporary",
    )
    assert not db.has_been_sent("hr@ibm.example", contact_id=c_ibm)
    db.reset_failed_contact_to_draft(c_ibm)
    assert db.get_contact_by_id(c_ibm)["status"] == "Draft"

    # 8. Simulate full application restart with fresh EmailDatabase instance
    db_restarted = EmailDatabase(db_path)
    assert db_restarted.has_been_sent("recruiter@cognizant.example", contact_id=c_cog)
    assert len(db_restarted.get_permanent_send_history(status_filter="Sent")) == 1
    assert len(db_restarted.get_permanent_send_history(status_filter="Failed")) == 1


def test_extract_contacts_from_pdf():
    from reportlab.pdfgen import canvas
    from database import extract_contacts_from_pdf

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 750, "Company Name | HR Email ID")
    c.drawString(72, 730, "1. Cognizant - recruiter@cognizant.example")
    c.drawString(72, 710, "IBM")
    c.drawString(72, 695, "hr@ibm.example")
    c.drawString(72, 675, "careers@infosys.example")
    c.drawString(72, 655, "1. Cognizant - RECRUITER@COGNIZANT.EXAMPLE")  # duplicate
    c.save()

    df = extract_contacts_from_pdf(buf.getvalue())
    assert len(df) == 3
    mapping = dict(zip(df["HR Email ID"], df["Company Name"]))
    assert mapping["recruiter@cognizant.example"] == "Cognizant"
    assert mapping["hr@ibm.example"] == "IBM"
    assert mapping["careers@infosys.example"] == "Infosys"


def test_bulk_assign_preserve_and_default_auto_assign(tmp_path: Path):
    db = EmailDatabase(tmp_path / "bulk_assign.db")
    c1 = db.add_contact("Alpha", "hr@alpha.example")
    c2 = db.add_contact("Beta", "hr@beta.example")

    # Assign custom PDF to Alpha first
    db.set_contact_resume(c1, "contacts/1_Alpha.pdf", "Alpha.pdf", resume_size=1024)

    # Bulk assign preserving existing -> only Beta updates!
    updated = db.bulk_assign_resume(
        [c1, c2], "library/Shared.pdf", "Shared.pdf", resume_size=2048, only_unassigned=True
    )
    assert updated == 1
    assert db.get_contact_by_id(c1)["resume_filename"] == "Alpha.pdf"
    assert db.get_contact_by_id(c2)["resume_filename"] == "Shared.pdf"

    # Explicit replace -> both update
    updated_all = db.bulk_assign_resume(
        [c1, c2], "library/NewShared.pdf", "NewShared.pdf", resume_size=3072, only_unassigned=False
    )
    assert updated_all == 2
    assert db.get_contact_by_id(c1)["resume_filename"] == "NewShared.pdf"
    assert db.get_contact_by_id(c2)["resume_filename"] == "NewShared.pdf"

    # Newly imported contacts automatically receive default_resume
    res = db.bulk_insert_contacts(
        [{"Company Name": "Gamma", "HR Email ID": "hr@gamma.example"}],
        default_resume={"stored_path": "library/Default.pdf", "filename": "Default.pdf", "size_bytes": 4096},
    )
    assert res["inserted"] == 1
    gamma = [c for c in db.get_contacts() if c["company_name"] == "Gamma"][0]
    assert gamma["resume_filename"] == "Default.pdf"
    assert gamma["resume_path"] == "library/Default.pdf"
