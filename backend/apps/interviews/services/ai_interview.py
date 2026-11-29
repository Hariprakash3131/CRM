"""Round 1 AI interview (brief §6.3). All scoring through ai_engine (rule 3):
- questions: ai.generate_questions from the job + the candidate's CV (8–12);
- each answer: ai.score_answer → 0–100 with five dimensions, reason and evidence quoted from the
  answer; a weak answer (< 60) gets one follow-up question (at most MAX_FOLLOW_UPS);
- scorecard: per dimension the average over the main questions (unanswered = 0), weighted
  35/25/20/10/10 (company setting) → total; Pass ≥ 60 (company setting).
Recording only after the candidate's recording consent; the transcript is saved with it.
AI recommends: Pass moves the application to Round 1 passed; Fail waits for a recruiter.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.ai_engine import service as ai
from apps.candidates.models import FileKind
from apps.candidates.services.screening import profile_payload
from apps.candidates.services.status import change_status
from apps.interviews.models import (
    AIInterviewAnswer,
    AIInterviewQuestion,
    Interview,
    InterviewKind,
    InterviewRound,
    InterviewStatus,
    PassFail,
    Recording,
    Scorecard,
    Transcript,
)
from apps.interviews.services.booking import BOOKED, ScheduleError, _event
from apps.platform.models import Consent, ConsentKind
from apps.platform.services.audit import client_ip
from apps.platform.services.company_settings import get_setting
from apps.platform.services.notifications import notify
from common.statuses import CandidateStatus
from common.storage import azure_configured, file_exists

DIMENSIONS = ["technical", "problem_solving", "practical", "communication", "confidence"]
QUESTION_COUNT = 10
EARLY_JOIN = timedelta(minutes=10)
LATE_JOIN = timedelta(minutes=15)
OVERTIME = timedelta(minutes=5)
WEAK_BELOW = 60
MAX_FOLLOW_UPS = 3
Q = AIInterviewQuestion.Source


def _two(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _check_kind(interview: Interview) -> None:
    if interview.round != InterviewRound.ROUND1 or interview.kind != InterviewKind.AI:
        raise ScheduleError("not_ai_interview", "This is not an AI interview.", 404)


def _cv_text(candidate) -> str:
    f = candidate.files.filter(kind=FileKind.CV, parse_status="parsed").order_by("-id").first()
    return f.extracted_text if f else ""


# ------------------------------------------------------------------ start


@transaction.atomic
def start(interview: Interview, *, recording_consent: bool, user=None, request=None) -> Interview:
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate__user")
        .get(pk=interview.pk)
    )
    _check_kind(interview)
    now = timezone.now()
    if interview.status == InterviewStatus.IN_PROGRESS:
        return interview  # page reload
    if interview.status not in BOOKED:
        raise ScheduleError("not_scheduled", "This interview is not scheduled.", 409)
    if now < interview.scheduled_at - EARLY_JOIN:
        raise ScheduleError("too_early", "You can join 10 minutes before the start time.", 409)
    if now > interview.scheduled_at + LATE_JOIN:
        raise ScheduleError("too_late", "The joining time has passed.", 409)
    app, cand = interview.application, interview.application.candidate
    consent_user = user or cand.user
    if recording_consent and consent_user is not None:
        Consent.objects.create(
            company_id=interview.company_id,
            user=consent_user,
            kind=ConsentKind.RECORDING,
            version="1.0",
            granted=True,
            context_type="interview",
            context_id=interview.pk,
            ip=client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request else ""),
        )
    if not interview.ai_questions.exists():
        outcome = ai.generate_questions(
            app.job.company,
            job=app.job,
            profile=profile_payload(cand),
            cv_text=_cv_text(cand),
            count=QUESTION_COUNT,
            obj=interview,
        )
        AIInterviewQuestion.objects.bulk_create(
            AIInterviewQuestion(
                company_id=interview.company_id,
                interview=interview,
                order=i * 10,
                text=q["text"],
                topic=q.get("topic", "")[:80],
                source=Q.CV if q.get("source") == "cv" else Q.JOB,
                expected_points=q.get("expected_points", []),
                ai_result=outcome.result,
            )
            for i, q in enumerate(outcome.data["questions"], 1)
        )
    interview.status = InterviewStatus.IN_PROGRESS
    interview.started_at = now
    interview.duration_min = max(20, min(30, interview.duration_min))
    interview.save()
    _event(
        interview,
        "ai_interview_started",
        "Round 1 AI interview started",
        {"recording_consent": bool(recording_consent and consent_user is not None)},
    )
    return interview


def has_recording_consent(interview: Interview) -> bool:
    return Consent.objects.filter(
        company_id=interview.company_id,
        kind=ConsentKind.RECORDING,
        granted=True,
        context_type="interview",
        context_id=interview.pk,
        withdrawn_at__isnull=True,
    ).exists()


def deadline(interview: Interview):
    return interview.started_at + timedelta(minutes=interview.duration_min) + OVERTIME


def next_question(interview: Interview) -> AIInterviewQuestion | None:
    return interview.ai_questions.filter(answer__isnull=True).order_by("order", "id").first()


def state(interview: Interview) -> dict:
    interview.refresh_from_db()
    q = next_question(interview) if interview.status == InterviewStatus.IN_PROGRESS else None
    main = interview.ai_questions.exclude(source=Q.FOLLOW_UP)
    return {
        "interview_id": interview.pk,
        "status": interview.status,
        "duration_min": interview.duration_min,
        "seconds_left": (
            max(0, int((deadline(interview) - timezone.now()).total_seconds()))
            if interview.status == InterviewStatus.IN_PROGRESS
            else None
        ),
        "answered": AIInterviewAnswer.objects.filter(question__interview=interview).count(),
        "total": main.count(),
        "recording_allowed": has_recording_consent(interview),
        "question": (
            {"id": q.pk, "text": q.text, "topic": q.topic, "follow_up": q.source == Q.FOLLOW_UP}
            if q
            else None
        ),
        "result": interview.result or None,
    }


# ------------------------------------------------------------------ answers


def _live(interview: Interview) -> None:
    _check_kind(interview)
    if interview.status != InterviewStatus.IN_PROGRESS:
        raise ScheduleError("not_in_progress", "The interview is not in progress.", 409)


def answer(
    interview: Interview,
    *,
    question_id: int,
    transcript: str,
    duration_s: int = 0,
    audio_path: str = "",
) -> AIInterviewAnswer:
    interview = Interview.objects.select_related("application__job__company").get(pk=interview.pk)
    _live(interview)
    if timezone.now() > deadline(interview):
        finish(interview)
        raise ScheduleError("time_over", "Time is over; the interview was finished.", 409)
    q = next_question(interview)
    if q is None or q.pk != question_id:
        raise ScheduleError("wrong_question", "Answer the current question.", 409)
    job = interview.application.job
    outcome = ai.score_answer(  # outside the transaction: a failed call keeps its ai_results row
        job.company,
        question=q.text,
        answer=transcript or "",
        job_title=job.title,
        expected_points=q.expected_points,
        obj=q,
    )
    d = outcome.data
    with transaction.atomic():
        ans, created = AIInterviewAnswer.objects.get_or_create(
            question=q,
            defaults={
                "company_id": interview.company_id,
                "transcript": transcript or "",
                "audio_path": audio_path,
                "duration_s": max(0, min(int(duration_s or 0), 3600)),
                "score": _two(d["score"]),
                "ai_result": outcome.result,
            },
        )
        if not created:
            raise ScheduleError("already_answered", "This question was already answered.", 409)
        follow_ups = interview.ai_questions.filter(source=Q.FOLLOW_UP).count()
        if (
            d["score"] < WEAK_BELOW
            and d.get("follow_up")
            and q.source != Q.FOLLOW_UP
            and follow_ups < MAX_FOLLOW_UPS
        ):
            AIInterviewQuestion.objects.create(
                company_id=interview.company_id,
                interview=interview,
                order=q.order + 1,
                text=d["follow_up"],
                topic=q.topic,
                source=Q.FOLLOW_UP,
                parent=q,
                expected_points=q.expected_points,
                ai_result=outcome.result,
            )
    return ans


# ------------------------------------------------------------------ scorecard


def scorecard_numbers(per_question: list[dict | None], weights: dict) -> dict:
    """per_question: dimension dicts of the main questions (None = not answered → zeros)."""
    n = len(per_question) or 1
    dims = {
        k: _two(sum(Decimal(str((d or {}).get(k, 0))) for d in per_question) / n)
        for k in DIMENSIONS
    }
    total_w = sum(Decimal(str(weights[k])) for k in DIMENSIONS) or Decimal(100)
    total = _two(sum(dims[k] * Decimal(str(weights[k])) for k in DIMENSIONS) / total_w)
    return {"dimensions": dims, "total": total}


@transaction.atomic
def finish(interview: Interview) -> Scorecard:
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate")
        .get(pk=interview.pk)
    )
    _check_kind(interview)
    if hasattr(interview, "scorecard"):
        return interview.scorecard
    if interview.status != InterviewStatus.IN_PROGRESS:
        raise ScheduleError("not_in_progress", "The interview is not in progress.", 409)
    company = interview.application.job.company
    weights = get_setting(company, "round1.weights")
    pass_mark = Decimal(str(get_setting(company, "round1.pass_percent")))
    main = list(
        interview.ai_questions.exclude(source=Q.FOLLOW_UP)
        .order_by("order")
        .select_related("answer__ai_result")
    )
    follow = {
        f.parent_id: f
        for f in interview.ai_questions.filter(source=Q.FOLLOW_UP).select_related(
            "answer__ai_result"
        )
    }
    per_q, evidence, reasons = [], [], []
    for q in main:
        dims = _dims(q)
        f = follow.get(q.pk)
        fd = _dims(f) if f else None
        if dims and fd:  # a follow-up can lift a weak answer: keep the better of the two
            dims = {k: max(dims[k], fd[k]) for k in DIMENSIONS}
        per_q.append(dims)
        for item in (q, f):
            res = getattr(getattr(item, "answer", None), "ai_result", None) if item else None
            if res and res.output:
                evidence += [f"Q{q.order // 10}: {e}" for e in res.output.get("evidence", [])][:2]
                if res.output.get("reason"):
                    reasons.append(f"Q{q.order // 10}: {res.output['reason']}")
    numbers = scorecard_numbers(per_q, weights)
    answered = sum(1 for d in per_q if d)
    result = PassFail.PASS if numbers["total"] >= pass_mark else PassFail.FAIL
    if not evidence:
        evidence = [f"No answers given ({answered} of {len(main)} questions answered)."]
    summary = (
        f"Round 1 score {numbers['total']}% ({'Pass' if result == PassFail.PASS else 'Fail'}; "
        f"pass mark {pass_mark}%). {answered} of {len(main)} questions answered. "
        + " ".join(reasons[:6])
    )
    card = Scorecard.objects.create(
        company_id=interview.company_id,
        interview=interview,
        weights=weights,
        total=numbers["total"],
        result=result,
        summary=summary[:5000],
        evidence=evidence[:20],
        **numbers["dimensions"],
    )
    interview.status = InterviewStatus.COMPLETED
    interview.ended_at = timezone.now()
    interview.result, interview.score = result, numbers["total"]
    interview.save()
    _save_transcript(interview)
    _event(
        interview,
        "round1_scored",
        f"Round 1 scorecard: {numbers['total']}% – {result}",
        {"scorecard_id": card.pk, "total": float(numbers["total"]), "result": result},
    )
    app = interview.application
    if result == PassFail.PASS:
        change_status(app, CandidateStatus.ROUND1_PASSED)
    elif app.owner_id:  # AI recommends; a recruiter confirms a rejection (rule 4)
        notify(
            app.owner,
            kind="round1_failed",
            title=f"Round 1 below pass mark: {app.candidate.full_name} ({numbers['total']}%)",
            body="Review the scorecard and decide.",
            link=f"/interviews/{interview.pk}/scorecard",
        )
    return card


def _dims(q) -> dict | None:
    res = getattr(getattr(q, "answer", None), "ai_result", None)
    if res is None or not res.output:
        return None
    return {k: Decimal(str(res.output["dimensions"].get(k, 0))) for k in DIMENSIONS}


def _save_transcript(interview: Interview) -> Transcript:
    segments = []
    for q in interview.ai_questions.order_by("order", "id").select_related("answer"):
        a = getattr(q, "answer", None)
        segments.append(
            {
                "question": q.text,
                "answer": a.transcript if a else "",
                "follow_up": q.source == Q.FOLLOW_UP,
                "duration_s": a.duration_s if a else 0,
            }
        )
    text = "\n\n".join(f"Q: {s['question']}\nA: {s['answer'] or '(no answer)'}" for s in segments)
    rec = interview.recordings.filter(deleted_at__isnull=True).order_by("-id").first()
    t, _ = Transcript.objects.update_or_create(
        interview=interview,
        defaults={
            "company_id": interview.company_id,
            "text": text,
            "segments": segments,
            "recording": rec,
        },
    )
    return t


# ------------------------------------------------------------------ recording (consent first)


def recording_path(interview: Interview, content_type: str) -> str:
    if not has_recording_consent(interview):
        raise ScheduleError(
            "consent_required", "Recording needs the candidate's consent ('I agree').", 403
        )
    if interview.status not in (InterviewStatus.IN_PROGRESS, InterviewStatus.COMPLETED):
        raise ScheduleError("not_in_progress", "The interview is not in progress.", 409)
    ext = content_type.split("/")[1]
    n = (interview.recordings.aggregate(m=Max("id"))["m"] or 0) + 1
    return f"companies/{interview.company_id}/interviews/{interview.pk}/recording-{n}.{ext}"


@transaction.atomic
def save_recording(
    interview: Interview, *, path: str, duration_s: int, size_bytes: int
) -> Recording:
    consent = (
        Consent.objects.filter(
            company_id=interview.company_id,
            kind=ConsentKind.RECORDING,
            granted=True,
            context_type="interview",
            context_id=interview.pk,
            withdrawn_at__isnull=True,
        )
        .order_by("-id")
        .first()
    )
    if consent is None:
        raise ScheduleError(
            "consent_required", "Recording needs the candidate's consent ('I agree').", 403
        )
    prefix = f"companies/{interview.company_id}/interviews/{interview.pk}/recording-"
    if not path.startswith(prefix):
        raise ScheduleError("invalid_path", "Upload the recording with the upload URL first.")
    if not azure_configured() and not file_exists(path):
        raise ScheduleError("not_uploaded", "The recording file was not uploaded.")
    days = int(get_setting(interview.application.job.company, "retention.recording_days"))
    rec = Recording.objects.create(
        company_id=interview.company_id,
        interview=interview,
        consent=consent,
        path=path,
        duration_s=max(0, duration_s),
        size_bytes=max(0, size_bytes),
        delete_after=timezone.localdate() + timedelta(days=days),
    )
    Transcript.objects.filter(interview=interview).update(recording=rec)
    return rec
