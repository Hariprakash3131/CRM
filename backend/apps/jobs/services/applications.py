"""Applications from every source (career page, job feeds, referral, bulk upload, email).

One entry point, `submit_application`, so the duplicate check (brief §5 step 2: "System checks
duplicates by email and phone and links to the existing profile") is the same everywhere.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.candidates.models import Candidate, CandidateFile, FileKind, TimelineEvent
from apps.candidates.services.status import change_status
from apps.jobs.models import Application, DuplicateMatch, Job, Source
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from common.hashing import email_hash, mask_email, normalize_email, normalize_phone, phone_hash
from common.statuses import CandidateStatus
from common.storage import put_file

log = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CV_TYPES = {".pdf": (PDF_MIME, b"%PDF"), ".docx": (DOCX_MIME, b"PK\x03\x04")}
CONSENT_VERSION = "1.0"


class ApplicationError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass
class CvUpload:
    content: bytes
    name: str


@dataclass
class Consent:
    """Data-use consent shown with the form (rule 8). `basis` says how it was given."""

    basis: str  # "applicant_form" | "recruiter_upload" | "email_application" | "job_feed"
    ip: str | None = None
    user_agent: str = ""
    version: str = CONSENT_VERSION


@dataclass
class Outcome:
    application: Application
    candidate: Candidate
    created_candidate: bool
    duplicate_match: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def reference(self) -> str:
        return reference_for(self.application)


def reference_for(application: Application) -> str:
    return f"APP-{application.pk:06d}"


def check_cv(cv: CvUpload) -> tuple[str, str]:
    """Return (extension, mime). Checks type by name *and* file signature, and the size."""
    name = (cv.name or "").lower()
    ext = next((e for e in CV_TYPES if name.endswith(e)), None)
    if not ext:
        raise ApplicationError("cv_type", "Upload your CV as a PDF or Word (.docx) file.")
    mime, magic = CV_TYPES[ext]
    if not cv.content.startswith(magic):
        raise ApplicationError("cv_type", "The file does not look like a real PDF or Word file.")
    if len(cv.content) > settings.CV_MAX_BYTES:
        mb = settings.CV_MAX_BYTES // (1024 * 1024)
        raise ApplicationError("cv_too_large", f"The CV must be {mb} MB or smaller.")
    return ext, mime


def find_existing(company, email: str, phone: str) -> tuple[Candidate | None, str, list[str]]:
    """Duplicate check on the HMAC hashes (the values themselves are encrypted)."""
    e_hash = email_hash(email)
    p_hash = phone_hash(phone) if phone else ""
    cond = Q(email_hash=e_hash)
    if p_hash:
        cond |= Q(phone_hash=p_hash)
    matches = list(Candidate.objects.filter(company=company).filter(cond).order_by("id")[:5])
    by_email = next((c for c in matches if c.email_hash == e_hash), None)
    by_phone = next((c for c in matches if p_hash and c.phone_hash == p_hash), None)
    notes: list[str] = []
    if by_email and by_phone and by_email.pk != by_phone.pk:
        notes.append(f"Phone is also on candidate #{by_phone.pk}; linked by email.")
    if by_email and by_phone and by_email.pk == by_phone.pk:
        return by_email, DuplicateMatch.EMAIL_PHONE, notes
    if by_email:
        return by_email, DuplicateMatch.EMAIL, notes
    if by_phone:
        notes.append(f"Applied with a different email ({mask_email(email)}).")
        return by_phone, DuplicateMatch.PHONE, notes
    return None, "", notes


def resolve_source(company, code: str | None, default: str) -> Source | None:
    qs = Source.objects.filter(company=company, is_active=True)
    return qs.filter(code=code or default).first() or qs.filter(code=default).first()


def _store_cv(candidate: Candidate, cv: CvUpload, ext: str, mime: str) -> CandidateFile:
    path = f"companies/{candidate.company_id}/candidates/{candidate.pk}/cv/{uuid.uuid4().hex}{ext}"
    put_file(path, cv.content)
    return CandidateFile.objects.create(
        company_id=candidate.company_id,
        candidate=candidate,
        kind=FileKind.CV,
        path=path,
        original_name=cv.name[:255],
        mime=mime,
        size_bytes=len(cv.content),
    )


def _get_or_create_candidate(company, *, full_name, email, phone, source, actor):
    existing, match, notes = find_existing(company, email, phone)
    if existing:
        if phone and not existing.phone:
            existing.phone = phone
            existing.save()
        return existing, False, match, notes
    try:
        with transaction.atomic():  # savepoint: a parallel request may create the same email
            candidate = Candidate.objects.create(
                company=company,
                full_name=full_name.strip()[:200],
                email=email,
                phone=phone,
                source=source,
                owner=actor if getattr(actor, "user_type", "") == "staff" else None,
            )
        return candidate, True, "", notes
    except IntegrityError:
        candidate = Candidate.objects.get(company=company, email_hash=email_hash(email))
        return candidate, False, DuplicateMatch.EMAIL, notes


@transaction.atomic
def submit_application(
    company,
    job: Job,
    *,
    full_name: str,
    email: str,
    phone: str = "",
    cv: CvUpload | None,
    consent: Consent,
    source_code: str | None = None,
    default_source: str = "career-page",
    referred_by: str = "",
    actor=None,
    notify_candidate: bool = True,
    applied_at: datetime | None = None,
) -> Outcome:
    if job.company_id != company.pk:
        raise ApplicationError("not_found", "Job not found.", 404)
    email = normalize_email(email)
    if not email:
        raise ApplicationError("email_required", "An email address is needed.")
    try:
        phone = normalize_phone(phone)
    except ValueError as exc:
        raise ApplicationError("phone_invalid", str(exc)) from exc
    ext = mime = ""
    if cv is not None:
        ext, mime = check_cv(cv)

    source = resolve_source(company, source_code, default_source)
    candidate, created, match, notes = _get_or_create_candidate(
        company, full_name=full_name, email=email, phone=phone, source=source, actor=actor
    )
    if Application.objects.filter(job=job, candidate=candidate).exists():
        raise ApplicationError(
            "already_applied", "An application with these details already exists for this job.", 409
        )
    when = applied_at or timezone.now()
    try:
        with transaction.atomic():
            application = Application.objects.create(
                company=company,
                job=job,
                candidate=candidate,
                source=source,
                applied_at=when,
                owner_id=job.owner_id,
                team_id=job.team_id,
                referred_by=referred_by[:200],
                duplicate_match=match,
            )
    except IntegrityError as exc:  # same person, same job, two requests at once
        raise ApplicationError(
            "already_applied", "An application with these details already exists for this job.", 409
        ) from exc

    file = _store_cv(candidate, cv, ext, mime) if cv is not None else None
    change_status(application, CandidateStatus.APPLIED, actor=actor, at=applied_at)
    TimelineEvent.objects.create(
        company=company,
        candidate=candidate,
        application=application,
        kind="applied",
        title=f"Applied for {job.title}",
        payload={
            "source": source.code if source else "",
            "cv_file_id": file.pk if file else None,
            "consent": {
                "kind": "data_use",
                "basis": consent.basis,
                "version": consent.version,
                "at": timezone.now().isoformat(),
                "ip": consent.ip,
                "user_agent": consent.user_agent[:255],
            },
        },
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
    if match:
        TimelineEvent.objects.create(
            company=company,
            candidate=candidate,
            application=application,
            kind="duplicate_linked",
            title=f"Matched existing candidate by {DuplicateMatch(match).label.lower()}",
            payload={"match": match, "notes": notes},
        )
    if notify_candidate:
        try:
            send_message(
                company,
                channel="email",
                to=candidate.email,
                template_code="application_received",
                context={
                    "name": candidate.full_name,
                    "job_title": job.title,
                    "reference": reference_for(application),
                },
                related=application,
            )
        except TemplateNotFound:
            log.warning("application_received template missing for company %s", company.pk)
    # M3 screening pipeline, queued after the acknowledgement so that email goes out first
    from apps.candidates.tasks import screen_application

    transaction.on_commit(lambda: screen_application.delay(application.pk))
    return Outcome(application, candidate, created, match, notes)
