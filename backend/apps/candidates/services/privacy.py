"""Privacy (brief §6.5, CLAUDE.md rule 8, DPDP Act 2023).

- Retention: interview recordings, proctoring clips / screenshots and ID photos are deleted
  after `retention.recording_days` (company setting, default 90); scores, reports, transcripts
  of scoring and the audit trail are kept. Every deletion is audit logged (rule 7).
- Export: a candidate downloads everything we hold about them (JSON + their uploaded files).
- Deletion: a candidate asks; HR approves (or refuses with a reason); the person is anonymised
  — identity, contact, files, recordings, chat text and free-text answers are removed — while
  anonymous scores stay for the company's statistics.
"""

from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import timedelta

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

from apps.candidates.models import Candidate, DataRequest, TimelineEvent
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.models import Company, Consent, MessageLog
from apps.platform.services.audit import log_event
from apps.platform.services.company_settings import get_setting
from apps.platform.services.notifications import notify
from common.storage import delete_file, put_file, read_file

log = logging.getLogger(__name__)
K, S = DataRequest.Kind, DataRequest.Status
EXPORT_KEEP_DAYS = 7
DELETED = "[deleted]"


class PrivacyError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


# ------------------------------------------------------------------ retention


def run_retention(now=None) -> dict:
    """Beat, daily. Returns counts per company slug."""
    from apps.aptitude.models import PrecheckResult, Violation
    from apps.interviews.models import Recording

    now = now or timezone.now()
    out = {}
    for company in Company.objects.filter(is_active=True):
        days = int(get_setting(company, "retention.recording_days"))
        cutoff = now - timedelta(days=days)
        counts = {"recordings": 0, "clips": 0, "id_photos": 0, "exports": 0}
        recs = Recording.objects.filter(company=company, deleted_at__isnull=True).filter(
            models_q_due(cutoff, now)
        )
        for rec in recs:
            delete_file(rec.path)
            rec.deleted_at, rec.path = now, ""
            rec.save(update_fields=["deleted_at", "path", "updated_at"])
            log_event(
                company=company,
                action="recording.deleted",
                obj=rec,
                reason=f"Retention: older than {days} days",
            )
            counts["recordings"] += 1
        for v in Violation.objects.filter(
            company=company, clip_deleted_at__isnull=True, occurred_at__lt=cutoff
        ):
            for p in (v.clip_path, v.screenshot_path):
                delete_file(p)
            had_files = bool(v.clip_path or v.screenshot_path)
            v.clip_path = v.screenshot_path = ""
            v.clip_deleted_at = now
            v.save(update_fields=["clip_path", "screenshot_path", "clip_deleted_at", "updated_at"])
            if had_files:
                log_event(
                    company=company,
                    action="clip.deleted",
                    obj=v,
                    reason=f"Retention: older than {days} days",
                )
                counts["clips"] += 1
        for pre in PrecheckResult.objects.filter(company=company, created_at__lt=cutoff).exclude(
            id_photo_path=""
        ):
            delete_file(pre.id_photo_path)
            pre.id_photo_path = ""
            pre.save(update_fields=["id_photo_path", "updated_at"])
            log_event(
                company=company,
                action="id_photo.deleted",
                obj=pre,
                reason=f"Retention: older than {days} days",
            )
            counts["id_photos"] += 1
        for req in DataRequest.objects.filter(
            company=company,
            kind=K.EXPORT,
            status=S.DONE,
            completed_at__lt=now - timedelta(days=EXPORT_KEEP_DAYS),
        ).exclude(file_path=""):
            delete_file(req.file_path)
            req.file_path = ""
            req.save(update_fields=["file_path", "updated_at"])
            counts["exports"] += 1
        out[company.slug] = counts
    return out


def models_q_due(cutoff, now):
    from django.db.models import Q

    return Q(delete_after__lte=now.date()) | Q(created_at__lt=cutoff)


# ------------------------------------------------------------------ export


def _open_request(candidate, kind) -> DataRequest | None:
    return DataRequest.objects.filter(
        candidate=candidate, kind=kind, status__in=[S.PENDING, S.PROCESSING]
    ).first()


@transaction.atomic
def request_export(candidate: Candidate, *, request=None) -> DataRequest:
    if _open_request(candidate, K.EXPORT):
        raise PrivacyError("already_requested", "Your data export is being prepared.", 409)
    req = DataRequest.objects.create(
        company_id=candidate.company_id, candidate=candidate, kind=K.EXPORT, status=S.PENDING
    )
    log_event(
        company=candidate.company_id,
        actor=getattr(request, "user", None),
        action="data.export_requested",
        obj=req,
        request=request,
    )
    from apps.candidates.tasks import build_data_export

    transaction.on_commit(lambda: build_data_export.delay(req.pk))
    return req


def collect(candidate: Candidate) -> dict:
    """Everything about the person, readable (decrypted for them)."""
    from apps.aptitude.models import TestAttempt
    from apps.hiring.models import Offer, OnboardingDocument
    from apps.interviews.models import Interview

    apps_ = list(candidate.applications.select_related("job"))
    return {
        "generated_at": timezone.now(),
        "profile": {
            "full_name": candidate.full_name,
            "email": candidate.email,
            "phone": candidate.phone,
            "gender": candidate.gender,
            "date_of_birth": candidate.date_of_birth,
            "location": candidate.location,
            "current_title": candidate.current_title,
            "current_company": candidate.current_company,
            "total_experience_months": candidate.total_exp_months,
            "current_ctc": candidate.current_ctc,
            "expected_ctc": candidate.expected_ctc,
            "notice_days": candidate.notice_days,
            "availability": candidate.availability,
            "highest_qualification": candidate.highest_qualification,
        },
        "skills": list(candidate.skills.values("name", "source")),
        "experience": list(
            candidate.experience.values(
                "company_name", "title", "start_date", "end_date", "is_current"
            )
        ),
        "education": list(
            candidate.education.values("degree", "field_of_study", "institution", "end_year")
        ),
        "projects": list(candidate.projects.values("title", "description", "tech")),
        "applications": [
            {
                "job": a.job.title,
                "status": a.status,
                "applied_at": a.applied_at,
                "history": list(a.status_history.values("to_status", "reason", "created_at")),
                "screening": list(
                    a.screening_results.values(
                        "score", "reason", "matched_skills", "missing_skills", "final_decision"
                    )
                ),
            }
            for a in apps_
        ],
        "tests": list(
            TestAttempt.objects.filter(invite__application__candidate=candidate).values(
                "status", "percent", "integrity_score", "passed", "review_status", "submitted_at"
            )
        ),
        "interviews": list(
            Interview.objects.filter(application__candidate=candidate).values(
                "round", "status", "scheduled_at", "score", "result"
            )
        ),
        "offers": list(
            Offer.objects.filter(application__candidate=candidate).values(
                "designation", "joining_date", "location", "status", "sent_at", "accepted_at"
            )
        ),
        "onboarding_documents": list(
            OnboardingDocument.objects.filter(application__candidate=candidate).values(
                "kind", "status", "uploaded_at"
            )
        ),
        "consents": (
            list(
                Consent.objects.filter(user_id=candidate.user_id).values(
                    "kind", "granted", "version", "created_at", "withdrawn_at"
                )
            )
            if candidate.user_id
            else []
        ),
        "timeline": list(candidate.timeline.values("kind", "title", "created_at")),
    }


def build_export(request_id: int) -> DataRequest:
    req = DataRequest.objects.select_related("candidate").get(pk=request_id)
    if req.status not in (S.PENDING, S.PROCESSING):
        return req
    DataRequest.objects.filter(pk=req.pk).update(status=S.PROCESSING)
    cand = req.candidate
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "my-data.json",
            json.dumps(collect(cand), cls=DjangoJSONEncoder, indent=2, ensure_ascii=False),
        )
        for f in cand.files.all():
            try:
                z.writestr(f"files/{f.pk}-{f.original_name}", read_file(f.path))
            except (FileNotFoundError, ValueError):
                pass
    path = f"companies/{cand.company_id}/data-exports/{req.pk}.zip"
    put_file(path, buf.getvalue())
    req.file_path, req.status, req.completed_at = path, S.DONE, timezone.now()
    req.save(update_fields=["file_path", "status", "completed_at", "updated_at"])
    try:
        send_message(
            cand.company,
            channel="email",
            to=cand.email,
            template_code="data_export_ready",
            context={
                "name": cand.full_name,
                "days": EXPORT_KEEP_DAYS,
                "portal_url": f"{settings.CAREER_SITE_URL}/portal/privacy",
            },
            related=req,
        )
    except TemplateNotFound:
        pass
    return req


# ------------------------------------------------------------------ deletion


@transaction.atomic
def request_deletion(candidate: Candidate, *, reason: str = "", request=None) -> DataRequest:
    if candidate.deleted_at:
        raise PrivacyError("already_deleted", "Your data has already been deleted.", 409)
    if _open_request(candidate, K.DELETE):
        raise PrivacyError("already_requested", "Your deletion request is being reviewed.", 409)
    req = DataRequest.objects.create(
        company_id=candidate.company_id,
        candidate=candidate,
        kind=K.DELETE,
        status=S.PENDING,
        reason=reason.strip(),
    )
    log_event(
        company=candidate.company_id,
        actor=getattr(request, "user", None),
        action="data.deletion_requested",
        obj=req,
        reason=reason,
        request=request,
    )
    from apps.platform.services.permissions import users_with_permission

    for user in users_with_permission(candidate.company_id, "candidates", "delete")[:5]:
        notify(
            user,
            kind="data_deletion",
            title=f"Data deletion request #{req.pk}",
            body=reason[:300],
            link=f"/privacy/requests/{req.pk}",
        )
    return req


@transaction.atomic
def decide_deletion(
    req: DataRequest, *, approve: bool, reason: str, actor, request=None
) -> DataRequest:
    req = DataRequest.objects.select_for_update().select_related("candidate").get(pk=req.pk)
    if req.kind != K.DELETE or req.status != S.PENDING:
        raise PrivacyError("not_pending", "This request is not waiting for a decision.", 409)
    reason = (reason or "").strip()
    if not approve and not reason:
        raise PrivacyError("reason_required", "Write why the request is refused.")
    req.handled_by, req.handled_reason = actor, reason
    req.completed_at = timezone.now()
    if approve:
        anonymise(req.candidate, actor=actor, request=request)
        req.status = S.DONE
    else:
        req.status = S.REJECTED
    req.save()
    log_event(
        company=req.company_id,
        actor=actor,
        action="data.deletion_" + ("done" if approve else "refused"),
        obj=req,
        reason=reason,
        request=request,
    )
    return req


def anonymise(candidate: Candidate, *, actor=None, request=None) -> None:
    """Remove the person; keep anonymous scores. Runs inside the caller's transaction."""
    from apps.aptitude.models import PrecheckResult, Violation
    from apps.chatbot.models import ChatMessage, ChatSession
    from apps.hiring.models import OnboardingDocument
    from apps.interviews.models import AIInterviewAnswer, Recording, Transcript

    cid = candidate.pk
    for f in candidate.files.all():
        delete_file(f.path)
    candidate.files.all().delete()
    for doc in OnboardingDocument.objects.filter(application__candidate=candidate):
        delete_file(doc.path)
        doc.path, doc.original_name = "", ""
        doc.save(update_fields=["path", "original_name", "updated_at"])
    for rec in Recording.objects.filter(
        interview__application__candidate=candidate, deleted_at__isnull=True
    ):
        delete_file(rec.path)
        rec.path, rec.deleted_at = "", timezone.now()
        rec.save(update_fields=["path", "deleted_at", "updated_at"])
    for v in Violation.objects.filter(attempt__invite__application__candidate=candidate):
        for p in (v.clip_path, v.screenshot_path):
            delete_file(p)
    Violation.objects.filter(attempt__invite__application__candidate=candidate).update(
        clip_path="", screenshot_path="", clip_deleted_at=timezone.now()
    )
    for pre in PrecheckResult.objects.filter(attempt__invite__application__candidate=candidate):
        delete_file(pre.id_photo_path)
    PrecheckResult.objects.filter(attempt__invite__application__candidate=candidate).update(
        id_photo_path=""
    )
    Transcript.objects.filter(interview__application__candidate=candidate).update(
        text=DELETED, segments=[]
    )
    AIInterviewAnswer.objects.filter(question__interview__application__candidate=candidate).update(
        transcript=DELETED, audio_path=""
    )
    sessions = ChatSession.objects.filter(candidate=candidate)
    ChatMessage.objects.filter(session__in=sessions).update(text=DELETED)
    for s in sessions:
        s.slots, s.wa_id, s.wa_id_hash = {}, "", ""
        s.save(update_fields=["slots", "wa_id", "wa_id_hash", "updated_at"])
    for m in MessageLog.objects.filter(
        company_id=candidate.company_id, to_hash__in=_contact_hashes(candidate)
    ):
        m.to_address, m.body = DELETED, DELETED
        m.save(update_fields=["to_address", "body", "updated_at"])
    TimelineEvent.objects.filter(candidate=candidate).update(payload={})
    candidate.skills.all().delete()
    candidate.experience.all().delete()
    candidate.education.all().delete()
    candidate.projects.all().delete()
    if candidate.user_id:
        user = candidate.user
        user.full_name, user.is_active = "Deleted candidate", False
        user.email = f"deleted-user-{user.pk}@deleted.invalid"
        user.phone = ""
        user.save()
    candidate.full_name = f"Deleted candidate #{cid}"
    candidate.email = f"deleted-{cid}@deleted.invalid"
    candidate.phone = ""
    candidate.gender, candidate.date_of_birth = "undisclosed", None
    candidate.photo_path = candidate.location = candidate.current_company = ""
    candidate.current_title = candidate.availability = candidate.highest_qualification = ""
    candidate.current_ctc = candidate.expected_ctc = None
    candidate.notice_days = None
    candidate.deleted_at = timezone.now()
    candidate.save()
    log_event(
        company=candidate.company_id,
        actor=actor,
        action="candidate.deleted",
        object_type="candidate",
        object_id=cid,
        request=request,
    )


def _contact_hashes(candidate) -> list[str]:
    from common.hashing import hmac_hash

    out = [hmac_hash(candidate.email, purpose="msg:email")]
    if candidate.phone:
        out += [
            hmac_hash(candidate.phone, purpose="msg:sms"),
            hmac_hash(candidate.phone, purpose="msg:whatsapp"),
        ]
    return out
