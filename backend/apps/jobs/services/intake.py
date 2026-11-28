"""CV intake without a form: bulk CV upload (recruiter) and application emails (job portals).

Both read contact details from the CV text and then call `submit_application`, so the duplicate
check is identical to the career page. Only ids and blob paths travel through Celery.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.candidates.services.cv_text import NeedsOCR, extract_text
from apps.jobs.models import ApplicationEmail, BulkUpload, BulkUploadItem, Job
from apps.jobs.services.applications import (
    ApplicationError,
    Consent,
    CvUpload,
    check_cv,
    submit_application,
)
from common.hashing import hmac_hash, normalize_email
from common.statuses import JobStatus
from common.storage import put_file, read_file

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}\b")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{2,60}$")
HEADINGS = {"curriculum vitae", "resume", "résumé", "cv", "profile", "summary"}
BULK_OPEN = {JobStatus.OPEN, JobStatus.ON_HOLD}


@dataclass
class Contact:
    full_name: str
    email: str
    phone: str


def contact_from_cv(text: str, fallback_name: str = "") -> Contact:
    email = EMAIL_RE.search(text)
    phone = PHONE_RE.search(text)
    name = ""
    for line in (ln.strip() for ln in text.splitlines()):
        if not line or line.lower() in HEADINGS:
            continue
        if NAME_RE.match(line) and len(line.split()) <= 5:
            name = line
        break  # the name is the first real line of a CV, or we do not guess
    return Contact(
        full_name=name or fallback_name,
        email=email.group(0) if email else "",
        phone=phone.group(0) if phone else "",
    )


# ---------------------------------------------------------------- bulk CV upload


@transaction.atomic
def start_bulk_upload(job: Job, files: list[CvUpload], *, actor, notify: bool) -> BulkUpload:
    """Store the files and queue one Celery task per file. Rejects bad files up front."""
    from apps.jobs.tasks import process_bulk_item

    if job.status not in BULK_OPEN:
        raise ApplicationError("job_not_open", "CVs can be added only to open or on-hold jobs.")
    upload = BulkUpload.objects.create(
        company_id=job.company_id,
        job=job,
        uploaded_by=actor,
        notify_candidates=notify,
        total=len(files),
        status=BulkUpload.Status.PROCESSING,
    )
    item_ids = []
    for f in files:
        item = BulkUploadItem(company_id=job.company_id, upload=upload, original_name=f.name[:255])
        try:
            ext, _ = check_cv(f)
        except ApplicationError as exc:
            item.status, item.error = BulkUploadItem.Status.FAILED, str(exc)
            item.save()
            continue
        item.path = put_file(
            f"companies/{job.company_id}/bulk/{upload.pk}/{uuid.uuid4().hex}{ext}", f.content
        )
        item.save()
        item_ids.append(item.pk)
    failed = upload.total - len(item_ids)
    if failed:
        BulkUpload.objects.filter(pk=upload.pk).update(failed_count=failed)
    if not item_ids:
        _finish(upload.pk)
    for pk in item_ids:
        transaction.on_commit(lambda pk=pk: process_bulk_item.delay(pk))
    upload.refresh_from_db()
    return upload


def _finish(upload_id: int) -> None:
    BulkUpload.objects.filter(pk=upload_id).update(
        status=BulkUpload.Status.DONE, finished_at=timezone.now()
    )


def process_bulk_item(item_id: int) -> str:
    item = BulkUploadItem.objects.select_related("upload__job__company", "upload__uploaded_by").get(
        pk=item_id
    )
    if item.status != BulkUploadItem.Status.PENDING:
        return item.status  # Celery retried a finished item
    upload = item.upload
    counter = "failed_count"
    try:
        content = read_file(item.path)
        text = extract_text(content, filename=item.original_name)
        contact = contact_from_cv(text, fallback_name=_name_from_file(item.original_name))
        if not contact.email:
            raise ApplicationError("no_email", "No email address found in the CV.")
        outcome = submit_application(
            upload.job.company,
            upload.job,
            full_name=contact.full_name or contact.email.split("@")[0],
            email=contact.email,
            phone=contact.phone,
            cv=CvUpload(content, item.original_name),
            consent=Consent(basis="recruiter_upload"),
            default_source="bulk-upload",
            actor=upload.uploaded_by,
            notify_candidate=upload.notify_candidates,
        )
        item.application = outcome.application
        if outcome.duplicate_match:
            item.status, counter = BulkUploadItem.Status.LINKED, "duplicate_count"
        else:
            item.status, counter = BulkUploadItem.Status.CREATED, "created_count"
    except ApplicationError as exc:
        item.status = (
            BulkUploadItem.Status.ALREADY_APPLIED
            if exc.code == "already_applied"
            else BulkUploadItem.Status.FAILED
        )
        counter = "duplicate_count" if exc.code == "already_applied" else "failed_count"
        item.error = str(exc)[:255]
    except NeedsOCR:
        item.status, item.error = BulkUploadItem.Status.FAILED, "Scanned CV: needs OCR (P5)."
    except Exception as exc:  # unreadable file etc.: record it, keep the batch going
        item.status, item.error = BulkUploadItem.Status.FAILED, f"Could not read file: {exc}"[:255]
    item.save()
    BulkUpload.objects.filter(pk=upload.pk).update(**{counter: F(counter) + 1})
    upload.refresh_from_db()
    if upload.created_count + upload.duplicate_count + upload.failed_count >= upload.total:
        _finish(upload.pk)
    return item.status


def _name_from_file(name: str) -> str:
    stem = re.sub(r"\.(pdf|docx)$", "", name, flags=re.I)
    stem = re.sub(r"(?i)\b(cv|resume)\b|[_\-.\d]+", " ", stem)
    return " ".join(w.capitalize() for w in stem.split())[:200]


# ---------------------------------------------------------------- application emails


@dataclass
class InboundEmail:
    message_id: str
    from_address: str
    from_name: str
    subject: str
    received_at: datetime
    attachments: list[tuple[str, bytes]] = field(default_factory=list)


JOB_REF_RE = re.compile(r"\[(?:JOB|job)-(\d+)\]")


def match_job(company, subject: str) -> Job | None:
    """Portals put our reference in the subject: "[JOB-12] Python Developer – Applicant"."""
    open_jobs = Job.objects.filter(company=company, status=JobStatus.OPEN)
    ref = JOB_REF_RE.search(subject or "")
    if ref:
        return open_jobs.filter(pk=int(ref.group(1))).first()
    lowered = (subject or "").lower()
    candidates = [j for j in open_jobs.only("id", "title") if j.title.lower() in lowered]
    return max(candidates, key=lambda j: len(j.title)) if candidates else None


def ingest_email(company, msg: InboundEmail) -> ApplicationEmail:
    """Idempotent per Message-ID. Never raises for a bad email; the row records the error."""
    row, created = ApplicationEmail.objects.get_or_create(
        company=company,
        message_id=msg.message_id[:255],
        defaults={
            "from_hash": hmac_hash(normalize_email(msg.from_address), purpose="email"),
            "subject": msg.subject[:255],
            "received_at": msg.received_at,
        },
    )
    if not created and row.processed:
        return row
    job = match_job(company, msg.subject)
    cv = next(
        (
            CvUpload(content, name)
            for name, content in msg.attachments
            if name.lower().endswith((".pdf", ".docx"))
        ),
        None,
    )
    try:
        if job is None:
            raise ApplicationError("no_job", "No open job matches the subject.")
        if cv is None:
            raise ApplicationError("no_cv", "No PDF or Word CV attached.")
        phone = ""
        try:
            phone = contact_from_cv(extract_text(cv.content, filename=cv.name)).phone
        except Exception:  # the CV is still stored; P5 parsing reports unreadable files
            pass
        outcome = submit_application(
            company,
            job,
            full_name=msg.from_name or msg.from_address.split("@")[0],
            email=msg.from_address,
            phone=phone,
            cv=cv,
            consent=Consent(basis="email_application"),
            default_source="email",
        )
        row.application, row.error = outcome.application, ""
    except ApplicationError as exc:
        row.error = f"{exc.code}: {exc}"[:1000]
    row.processed = True
    row.save()
    return row
