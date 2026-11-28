"""Bulk CV upload (Celery) and application-email ingest share the duplicate check."""

from datetime import timedelta
from email.message import EmailMessage

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.candidates.models import Candidate
from apps.jobs import mailbox, tasks
from apps.jobs.models import Application, ApplicationEmail, BulkUpload
from apps.jobs.services.intake import InboundEmail, contact_from_cv, ingest_email
from apps.platform.models import Integration

from .conftest import cv_pdf, cv_upload

pytestmark = pytest.mark.django_db

BULK = "/api/v1/applications/bulk-upload/"


def test_contact_from_cv():
    text = "Kavya Ramesh\nkavya.r@example.test | +91 98765 43210 | Chennai\nSkills: Python"
    c = contact_from_cv(text)
    assert (c.full_name, c.email, c.phone) == (
        "Kavya Ramesh",
        "kavya.r@example.test",
        "+91 98765 43210",
    )
    assert contact_from_cv("RESUME\n2019-2021 Acme\n", fallback_name="From File").full_name == (
        "From File"
    )


def test_bulk_upload_creates_links_and_reports_failures(
    api, staff, make_job, django_capture_on_commit_callbacks
):
    rec = staff["recruiter"]
    job = make_job(rec.company, rec)
    Candidate.objects.create(company=rec.company, full_name="Arun Vel", email="arun.v@example.test")
    files = [
        cv_upload("Kavya Ramesh", "kavya.r@example.test", "kavya.pdf"),
        cv_upload("Arun Vel", "arun.v@example.test", "arun_cv.pdf"),
        SimpleUploadedFile("notes.txt", b"not a cv", content_type="text/plain"),
    ]
    with django_capture_on_commit_callbacks(execute=True):
        r = api(rec).post(BULK, {"job": job.pk, "files": files}, format="multipart")
    assert r.status_code == 202, r.data
    upload = BulkUpload.objects.get(pk=r.data["id"])
    statuses = {i.original_name: i.status for i in upload.items.all()}
    assert statuses == {"kavya.pdf": "created", "arun_cv.pdf": "linked", "notes.txt": "failed"}
    assert (upload.total, upload.created_count, upload.duplicate_count, upload.failed_count) == (
        3,
        1,
        1,
        1,
    )
    assert upload.status == "done" and upload.finished_at

    apps_ = Application.objects.filter(job=job).select_related("source", "candidate")
    assert {a.source.code for a in apps_} == {"bulk-upload"}
    assert apps_.get(candidate__full_name="Arun Vel").duplicate_match == "email"

    polled = api(rec).get(f"/api/v1/bulk-uploads/{upload.pk}/")
    assert polled.status_code == 200 and len(polled.data["items"]) == 3

    # same CV again → already applied, counted as duplicate
    with django_capture_on_commit_callbacks(execute=True):
        r = api(rec).post(BULK, {"job": job.pk, "files": [cv_upload()]}, format="multipart")
    item = BulkUpload.objects.get(pk=r.data["id"]).items.get()
    assert item.status == "already_applied"


def test_bulk_upload_rules(api, staff, make_job):
    rec, other = staff["recruiter"], staff["recruiter2"]
    theirs = make_job(rec.company, other)
    draft = make_job(rec.company, rec, status="draft", title="Draft")
    body = lambda job: {"job": job.pk, "files": [cv_upload()]}  # noqa: E731
    assert api(rec).post(BULK, body(theirs), format="multipart").status_code == 404  # own scope
    r = api(rec).post(BULK, body(draft), format="multipart")
    assert r.status_code == 409 and r.data["code"] == "job_not_open"
    r = api(staff["interviewer"]).post(BULK, body(draft), format="multipart")
    assert r.status_code == 403  # no candidates.create


def _email(subject: str, *, attach: bool = True, msg_id: str = "<m1@portal.example.test>"):
    return InboundEmail(
        message_id=msg_id,
        from_address="meena.s@example.test",
        from_name="Meena Sundar",
        subject=subject,
        received_at=timezone.now() - timedelta(minutes=5),
        attachments=(
            [("Meena_CV.pdf", cv_pdf("Meena Sundar", "meena.s@example.test"))] if attach else []
        ),
    )


def test_application_email_is_ingested_once(company_a, staff, make_job):
    job = make_job(company_a, staff["hr"])
    row = ingest_email(company_a, _email(f"[JOB-{job.pk}] Applicant for Python Developer"))
    assert row.processed and row.error == "" and row.application.job == job
    assert row.application.source.code == "email"
    assert row.application.candidate.phone == "+919876543210"  # read from the CV
    again = ingest_email(company_a, _email(f"[JOB-{job.pk}] Applicant for Python Developer"))
    assert again.pk == row.pk and Application.objects.count() == 1


def test_application_email_matches_title_and_records_problems(company_a, staff, make_job):
    make_job(company_a, staff["hr"])
    ok = ingest_email(company_a, _email("New applicant: Python Developer (Naukri)"))
    assert ok.application is not None
    no_job = ingest_email(company_a, _email("Hello there", msg_id="<m2@x>"))
    assert no_job.processed and no_job.error.startswith("no_job")
    no_cv = ingest_email(company_a, _email("Python Developer", attach=False, msg_id="<m3@x>"))
    assert no_cv.error.startswith("no_cv")


def test_parse_mime_message():
    msg = EmailMessage()
    msg["From"] = "Meena Sundar <meena.s@example.test>"
    msg["Subject"] = "[JOB-7] Application"
    msg["Message-ID"] = "<abc@portal.example.test>"
    msg["Date"] = "Sat, 28 Nov 2026 10:00:00 +0530"
    msg.set_content("Please find my CV attached.")
    msg.add_attachment(cv_pdf(), maintype="application", subtype="pdf", filename="cv.pdf")
    parsed = mailbox.parse_message(msg.as_bytes())
    assert parsed.from_address == "meena.s@example.test" and parsed.from_name == "Meena Sundar"
    assert (
        parsed.subject == "[JOB-7] Application" and parsed.message_id == "<abc@portal.example.test>"
    )
    assert parsed.attachments[0][0] == "cv.pdf" and parsed.attachments[0][1].startswith(b"%PDF")


def test_poll_task_reads_enabled_mailboxes(company_a, company_b, staff, make_job, monkeypatch):
    job = make_job(company_a, staff["hr"])
    Integration.objects.create(
        company=company_a,
        kind="app_mailbox",
        is_enabled=True,
        config={"host": "imap.example.test", "username": "jobs", "password": "x"},
    )
    Integration.objects.create(company=company_b, kind="app_mailbox", is_enabled=False)
    seen = []

    class FakeMailbox:
        def __init__(self, config):
            assert config["host"] == "imap.example.test"

        def fetch_unseen(self):
            yield _email(f"[JOB-{job.pk}] Applicant"), lambda: seen.append(1)

    monkeypatch.setattr(mailbox, "ImapMailbox", FakeMailbox)
    assert tasks.poll_application_mailboxes() == {company_a.pk: 1}
    assert seen == [1] and ApplicationEmail.objects.get(company=company_a).application
    assert Integration.objects.get(company=company_a).status == "ok"
