"""AI resume screening (brief §6.1, build guide Step 5).

file → text (pdfplumber / python-docx / Document Intelligence for scans) → ai.parse_resume →
profile tables → fake-CV checks → ai.match_job with the job's weights → screening_results →
cutoff (≥60 Shortlisted · 40–59 Recruiter review · <40 Not qualified) → status + message.

Runs in Celery (`apps.candidates.tasks.screen_application`). Every score comes from the shared
AI service, which refuses output without a reason and evidence (rule 3).
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.ai_engine import service as ai
from apps.ai_engine.fake import norm
from apps.candidates.models import (
    Candidate,
    CandidateEducation,
    CandidateExperience,
    CandidateFile,
    CandidateProject,
    CandidateSkill,
    FileKind,
    ParseStatus,
    ScreeningResult,
    SkillSource,
    StatusHistory,
    TimelineEvent,
)
from apps.candidates.services import fake_cv, ocr
from apps.candidates.services.cv_text import NeedsOCR, extract_text
from apps.candidates.services.status import change_status
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.services.audit import log_event
from apps.platform.services.company_settings import get_setting
from apps.platform.services.notifications import notify
from common.hashing import hmac_hash
from common.statuses import CandidateStatus, ScreeningDecision
from common.storage import read_file

log = logging.getLogger(__name__)

C, D = CandidateStatus, ScreeningDecision
SCREENABLE = {C.APPLIED, C.PROFILE_COMPLETE, C.SCREENED}
OVERRIDABLE = {C.SCREENED, C.SHORTLISTED, C.NOT_QUALIFIED}
STATUS_FOR = {
    D.SHORTLISTED: C.SHORTLISTED,
    D.NOT_QUALIFIED: C.NOT_QUALIFIED,
    D.RECRUITER_REVIEW: C.SCREENED,
}


class ScreeningError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ settings per job


def weights_for(job) -> dict[str, int]:
    return job.screening_weights or get_setting(job.company, "screening.weights")


def cutoffs_for(job) -> dict[str, int]:
    return job.cutoffs or get_setting(job.company, "screening.cutoffs")


def blind_for(job) -> bool:
    if job.blind_mode is not None:
        return job.blind_mode
    return bool(get_setting(job.company, "screening.blind_mode"))


def decide(score: float | Decimal, cutoffs: dict[str, int]) -> str:
    score = float(score)
    if score >= cutoffs["shortlist"]:
        return D.SHORTLISTED
    if score >= cutoffs["review"]:
        return D.RECRUITER_REVIEW
    return D.NOT_QUALIFIED


# ------------------------------------------------------------------ CV file → text → profile


def _event(candidate, kind, title, *, application=None, payload=None, actor=None):
    return TimelineEvent.objects.create(
        company_id=candidate.company_id,
        candidate=candidate,
        application=application,
        kind=kind,
        title=title,
        payload=payload or {},
        actor=actor,
    )


def read_cv(file: CandidateFile) -> str:
    """Text of the CV; uses Document Intelligence when the PDF is a scan. Raises NeedsOCR when
    the file is scanned and OCR is not configured."""
    content = read_file(file.path)
    try:
        return extract_text(content, filename=file.original_name, mime=file.mime)
    except NeedsOCR:
        try:
            text = ocr.read_text(content)
        except ocr.OCRUnavailable as exc:
            raise NeedsOCR(str(exc)) from exc
        file.ocr_used = True
        return text


def _date(ym: str | None) -> date | None:
    parsed = fake_cv._ym(ym)
    return date(parsed[0], parsed[1], 1) if parsed else None


def save_profile(candidate: Candidate, data: dict) -> None:
    """Replace the CV-derived profile rows. Skills from the chatbot / recruiter stay."""
    co = candidate.company_id
    CandidateSkill.objects.filter(candidate=candidate, source=SkillSource.CV).delete()
    kept = set(
        CandidateSkill.objects.filter(candidate=candidate).values_list("normalized", flat=True)
    )
    skills = []
    for name in data.get("skills", []):
        key = norm(name)[:80]
        if key and key not in kept:
            kept.add(key)
            skills.append(
                CandidateSkill(company_id=co, candidate=candidate, name=name[:80], normalized=key)
            )
    CandidateSkill.objects.bulk_create(skills)

    CandidateExperience.objects.filter(candidate=candidate).delete()
    CandidateExperience.objects.bulk_create(
        CandidateExperience(
            company_id=co,
            candidate=candidate,
            company_name=(e.get("company") or "")[:160],
            title=(e.get("title") or "")[:160],
            start_date=_date(e.get("start")),
            end_date=_date(e.get("end")),
            is_current=bool(e.get("is_current")),
        )
        for e in data.get("experience", [])
    )
    CandidateEducation.objects.filter(candidate=candidate).delete()
    CandidateEducation.objects.bulk_create(
        CandidateEducation(
            company_id=co,
            candidate=candidate,
            degree=(e.get("degree") or "")[:120],
            end_year=e.get("year"),
        )
        for e in data.get("education", [])
    )
    CandidateProject.objects.filter(candidate=candidate, source=SkillSource.CV).delete()
    CandidateProject.objects.bulk_create(
        CandidateProject(
            company_id=co,
            candidate=candidate,
            title=(p.get("title") or "")[:200],
            tech=p.get("tech") or [],
        )
        for p in data.get("projects", [])
    )
    candidate.total_exp_months = int(data.get("total_experience_months") or 0)
    if data.get("education") and not candidate.highest_qualification:
        candidate.highest_qualification = (data["education"][0].get("degree") or "")[:160]
    candidate.save(update_fields=["total_exp_months", "highest_qualification", "updated_at"])


def profile_payload(candidate: Candidate) -> dict:
    """What match_job sees from the profile (fairness filter runs again inside the service)."""
    return {
        "skills": list(candidate.skills.values_list("name", flat=True)),
        "total_experience_months": candidate.total_exp_months,
        "experience": [
            {"title": e.title, "company": e.company_name, "is_current": e.is_current}
            for e in candidate.experience.all()
        ],
        "education": [{"degree": e.degree, "year": e.end_year} for e in candidate.education.all()],
        "projects": [{"title": p.title, "tech": p.tech} for p in candidate.projects.all()],
    }


def _mark(file: CandidateFile, status: str, error: str) -> None:
    CandidateFile.objects.filter(pk=file.pk).update(
        parse_status=status, error=error[:1000], updated_at=timezone.now()
    )


def ensure_parsed(file: CandidateFile) -> CandidateFile:
    """Text + profile + fake-CV checks, once per file. The AI call runs outside the DB
    transaction so a failed call still keeps its ai_results row and cost."""
    file = CandidateFile.objects.select_related("candidate__company").get(pk=file.pk)
    if file.parse_status == ParseStatus.PARSED:
        return file
    candidate = file.candidate
    try:
        text = read_cv(file)
    except NeedsOCR as exc:
        _mark(file, ParseStatus.NEEDS_OCR, str(exc))
        _event(candidate, "cv_needs_ocr", "Scanned CV: text could not be read automatically")
        raise
    except Exception as exc:
        _mark(file, ParseStatus.FAILED, f"Could not read the CV: {exc}")
        raise ScreeningError("cv_unreadable", "Could not read the CV file.") from exc
    outcome = ai.parse_resume(
        candidate.company, cv_text=text, candidate_name=candidate.full_name, obj=file
    )
    with transaction.atomic():
        locked = CandidateFile.objects.select_for_update().get(pk=file.pk)
        if locked.parse_status == ParseStatus.PARSED:  # a parallel task finished first
            return locked
        locked.extracted_text = text
        locked.ocr_used = file.ocr_used
        locked.text_hash = hmac_hash(fake_cv.normalised(text), purpose="cv_text")
        locked.parse_status, locked.parsed_at, locked.error = ParseStatus.PARSED, timezone.now(), ""
        locked.save()
        save_profile(candidate, outcome.data)
        flags = fake_cv.run_checks(locked, outcome.data.get("experience", []))
        _event(
            candidate,
            "cv_parsed",
            "CV read and profile updated",
            payload={
                "file_id": locked.pk,
                "ai_result_id": outcome.result.pk,
                "ocr": locked.ocr_used,
            },
        )
        if flags:
            _event(
                candidate,
                "cv_flagged",
                "CV flagged for review: " + ", ".join(CvFlagLabel(f.kind) for f in flags),
                payload={"flag_ids": [f.pk for f in flags]},
            )
    return locked


def CvFlagLabel(kind: str) -> str:  # noqa: N802 - tiny label helper
    from apps.candidates.models import CvFlag

    return CvFlag.Kind(kind).label.lower()


def latest_cv(candidate: Candidate) -> CandidateFile | None:
    return candidate.files.filter(kind=FileKind.CV).order_by("-created_at", "-id").first()


# ------------------------------------------------------------------ messages


MESSAGE_FOR = {D.SHORTLISTED: "screening_shortlisted", D.NOT_QUALIFIED: "screening_not_qualified"}


def send_decision_message(application, decision: str) -> list:
    code = MESSAGE_FOR.get(decision)
    if not code:
        return []  # recruiter review: no message until a person decides
    cand, job = application.candidate, application.job
    context = {"name": cand.full_name, "job_title": job.title}
    sent = []
    channels = ["email"] + (["whatsapp"] if decision == D.SHORTLISTED and cand.phone else [])
    for channel in channels:
        try:
            sent.append(
                send_message(
                    job.company,
                    channel=channel,
                    to=cand.email if channel == "email" else cand.phone,
                    template_code=code,
                    context=context,
                    related=application,
                    provider_variables={"name": cand.full_name, "job_title": job.title},
                )
            )
        except TemplateNotFound:
            log.warning("template %s/%s missing for company %s", code, channel, job.company_id)
    return sent


# ------------------------------------------------------------------ screening


def _apply_decision(application, decision: str, *, actor=None, reason: str = "") -> None:
    if application.status in (C.APPLIED, C.PROFILE_COMPLETE):
        change_status(application, C.SCREENED, actor=actor)
    target = STATUS_FOR[decision]
    if application.status != target:
        change_status(application, target, actor=actor, reason=reason)


def screen(application, file: CandidateFile, *, actor=None) -> ScreeningResult:
    """AI match (outside the transaction, so failed calls stay logged), then store the result
    and move the status under a row lock."""
    Application = type(application)
    application = Application.objects.select_related("job__company", "candidate").get(
        pk=application.pk
    )
    if application.status not in SCREENABLE:
        raise ScreeningError("not_screenable", "This application has moved past screening.")
    job, cand = application.job, application.candidate
    weights, cutoffs = weights_for(job), cutoffs_for(job)
    outcome = ai.match_job(
        job.company,
        job=job,
        cv_text=file.extracted_text,
        profile=profile_payload(cand),
        weights=weights,
        blind=blind_for(job),
        candidate_name=cand.full_name,
        obj=application,
    )
    d = outcome.data
    if not d.get("reason") or not d.get("evidence"):  # the service checks too; never store one
        raise ScreeningError("no_evidence", "AI result has no reason or evidence.")
    decision = decide(d["score"], cutoffs)
    with transaction.atomic():
        application = Application.objects.select_for_update().get(pk=application.pk)
        if application.status not in SCREENABLE:
            raise ScreeningError("not_screenable", "This application has moved past screening.")
        result = ScreeningResult.objects.create(
            company_id=application.company_id,
            application=application,
            ai_result=outcome.result,
            score=Decimal(str(d["score"])).quantize(Decimal("0.01")),
            breakdown=d["breakdown"],
            weights=d["weights"],
            matched_skills=d["matched_skills"],
            missing_skills=d["missing_skills"],
            experience_gap_months=d["experience_gap_months"],
            reason=d["reason"],
            evidence=d["evidence"],
            decision=decision,
            final_decision=decision,
        )
        _apply_decision(application, decision, actor=actor)
        _event(
            cand,
            "screened",
            f"AI match {result.score}% for {job.title}: {D(decision).label}",
            application=application,
            payload={
                "screening_result_id": result.pk,
                "score": float(result.score),
                "decision": decision,
            },
            actor=actor,
        )
        application.job, application.candidate = job, cand
        transaction.on_commit(lambda: send_decision_message(application, decision))
    return result


def screen_application(application_id: int) -> str:
    """Celery entry: parse the candidate's latest CV (once) and screen this application."""
    from apps.jobs.models import Application

    app = Application.objects.select_related("candidate", "job").get(pk=application_id)
    if app.status not in SCREENABLE:
        return "skipped"
    file = latest_cv(app.candidate)
    if file is None:
        _event(
            app.candidate, "screening_waiting", "Waiting for a CV before screening", application=app
        )
        return "no_cv"
    try:
        file = ensure_parsed(file)
        result = screen(app, file)
    except NeedsOCR:
        if app.owner_id:
            notify(
                app.owner,
                kind="cv_needs_ocr",
                title=f"Scanned CV needs review: {app.candidate.full_name}",
                link=f"/candidates/{app.candidate_id}",
            )
        return "needs_ocr"
    except (ScreeningError, ai.AIError) as exc:
        _event(
            app.candidate,
            "screening_failed",
            "AI screening could not finish; a recruiter should review",
            application=app,
            payload={"error": str(exc)[:500]},
        )
        return "failed"
    return result.final_decision


# ------------------------------------------------------------------ override (rule 4)


@transaction.atomic
def override(
    result: ScreeningResult, *, decision: str, reason: str, actor, request=None
) -> ScreeningResult:
    if decision not in D.values:
        raise ScreeningError("invalid_decision", "Unknown decision.")
    if not (reason or "").strip():
        raise ScreeningError("reason_required", "Write why you are changing the AI result.")
    result = (
        ScreeningResult.objects.select_for_update()
        .select_related("application__job", "application__candidate")
        .get(pk=result.pk)
    )
    app = result.application
    latest = app.screening_results.order_by("-created_at", "-id").first()
    if latest and latest.pk != result.pk:
        raise ScreeningError(
            "stale_result", "A newer screening result exists for this application."
        )
    if app.status not in OVERRIDABLE:
        raise ScreeningError("not_overridable", "This application has moved past screening.")
    before = result.final_decision
    if before == decision:
        raise ScreeningError("no_change", "The result already has this decision.")
    result.final_decision = decision
    result.overridden_by, result.override_reason, result.overridden_at = (
        actor,
        reason.strip(),
        timezone.now(),
    )
    result.save()
    _apply_decision(app, decision, actor=actor, reason=reason.strip())
    log_event(
        company=app.company_id,
        actor=actor,
        action="screening.override",
        obj=result,
        changes={"final_decision": [before, decision], "ai_score": float(result.score)},
        reason=reason.strip(),
        request=request,
    )
    _event(
        app.candidate,
        "screening_overridden",
        f"Screening changed to {D(decision).label} by {actor.full_name}",
        application=app,
        payload={"from": before, "to": decision, "reason": reason.strip()},
        actor=actor,
    )
    transaction.on_commit(lambda: send_decision_message(app, decision))
    return result


def was_shortlisted(application_ids) -> bool:
    return StatusHistory.objects.filter(
        application_id__in=list(application_ids), to_status=C.SHORTLISTED
    ).exists()
