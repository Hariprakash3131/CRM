"""Aptitude test engine (brief §6.2). The server is the authority (rule 6): the browser reports
events; the timer, strikes, integrity score, marks and pass/fail are decided here.

Life cycle of an attempt (created with the invite):
  not_started → precheck (camera, mic, screen share, full screen, ID photo) → consent →
  in_progress (paper generated, deadline set) → submitted | expired (time over, auto-marked)
                                             → frozen | terminated (3rd violation)
Review (rule 4): any attempt with a violation needs a recruiter decision (Valid / Malpractice
with a reason) before the candidate can be rejected; no rejection for eye movement alone.
Pass: percent above the test's pass mark and review cleared → Aptitude passed → Round 1.
"""

from __future__ import annotations

import hashlib
import random
import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.aptitude.models import (
    Answer,
    AttemptQuestion,
    AttemptStatus,
    PrecheckResult,
    Question,
    QuestionKind,
    ReviewStatus,
    TestAttempt,
    TestInvite,
    Violation,
)
from apps.candidates.models import TimelineEvent
from apps.candidates.services.status import change_status
from apps.platform.models import Consent, ConsentKind, User, UserType
from apps.platform.services.audit import client_ip, log_event
from apps.platform.services.company_settings import get_setting
from common.statuses import CandidateStatus, ViolationKind

S, R = AttemptStatus, ReviewStatus
LIVE = {S.IN_PROGRESS}
FINISHED = {S.SUBMITTED, S.EXPIRED, S.FROZEN, S.TERMINATED}
STRIKE_ACTIONS = {1: "warning", 2: "final_warning"}
ID_MATCH_MIN = Decimal("0.60")
GRACE = timedelta(seconds=30)  # network delay on the last answer
CONSENT_VERSION = "1.0"


class TestError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


# ------------------------------------------------------------------ tokens


def new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def attempt_for_token(token: str, *, allow_expired_invite: bool = False) -> TestAttempt:
    """The invite link opens the test. An expired link only matters before the test starts;
    once started, the test's own deadline applies."""
    invite = (
        TestInvite.objects.select_related(
            "test", "application__candidate", "application__job", "company"
        )
        .filter(token_hash=token_hash(token or ""))
        .first()
    )
    if invite is None:
        raise TestError("invalid_token", "This test link is not valid.", 404)
    attempt = invite.attempt
    attempt.invite = invite
    if (
        attempt.status in (S.NOT_STARTED, S.PRECHECK)
        and invite.expires_at <= timezone.now()
        and not allow_expired_invite
    ):
        raise TestError("token_expired", "This test link has expired.", 410)
    return attempt


# ------------------------------------------------------------------ before the test


def _candidate_user(attempt) -> User:
    """Consents belong to a user; candidates get a portal account (OTP login) if needed."""
    cand = attempt.invite.application.candidate
    if cand.user_id:
        return cand.user
    user = User.objects.filter(
        company_id=cand.company_id, user_type=UserType.CANDIDATE, email_hash=cand.email_hash
    ).first() or User.objects.create_user(
        company=cand.company,
        email=cand.email,
        user_type=UserType.CANDIDATE,
        full_name=cand.full_name,
    )
    cand.user = user
    cand.save(update_fields=["user", "updated_at"])
    return user


@transaction.atomic
def precheck(
    attempt,
    *,
    camera: bool,
    microphone: bool,
    screen_share: bool,
    fullscreen: bool,
    id_photo_path: str = "",
    id_match_score=None,
) -> PrecheckResult:
    attempt = TestAttempt.objects.select_for_update().get(pk=attempt.pk)
    if attempt.status not in (S.NOT_STARTED, S.PRECHECK):
        raise TestError("already_started", "The test has already started.", 409)
    score = Decimal(str(id_match_score)) if id_match_score is not None else None
    passed = (
        all([camera, microphone, screen_share, fullscreen])
        and bool(id_photo_path)
        and (score is not None and score >= ID_MATCH_MIN)
    )
    result, _ = PrecheckResult.objects.update_or_create(
        attempt=attempt,
        defaults={
            "company_id": attempt.company_id,
            "camera": camera,
            "microphone": microphone,
            "screen_share": screen_share,
            "fullscreen": fullscreen,
            "id_photo_path": id_photo_path,
            "id_match_score": score,
            "passed": passed,
        },
    )
    attempt.status = S.PRECHECK
    attempt.save(update_fields=["status", "updated_at"])
    return result


def precheck_problems(result: PrecheckResult | None) -> list[str]:
    if result is None:
        return ["Run the camera, microphone and screen-share check first."]
    problems = []
    for flag, label in (
        ("camera", "camera"),
        ("microphone", "microphone"),
        ("screen_share", "full-screen share"),
        ("fullscreen", "full screen"),
    ):
        if not getattr(result, flag):
            problems.append(f"Turn on the {label}.")
    if not result.id_photo_path:
        problems.append("Upload a photo of your ID.")
    elif result.id_match_score is None or result.id_match_score < ID_MATCH_MIN:
        problems.append("Your face did not match the ID photo. Try again in good light.")
    return problems


@transaction.atomic
def record_consent(attempt, *, rules_accepted: bool, recording: bool, request=None) -> None:
    if not (rules_accepted and recording):
        raise TestError("consent_required", "Accept the test rules and the recording to continue.")
    user = _candidate_user(attempt)
    for kind in (ConsentKind.PROCTORING, ConsentKind.RECORDING):
        Consent.objects.create(
            company_id=attempt.company_id,
            user=user,
            kind=kind,
            version=CONSENT_VERSION,
            granted=True,
            context_type="test_attempt",
            context_id=attempt.pk,
            ip=client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request else ""),
        )


def has_consent(attempt) -> bool:
    kinds = set(
        Consent.objects.filter(
            company_id=attempt.company_id,
            context_type="test_attempt",
            context_id=attempt.pk,
            granted=True,
            withdrawn_at__isnull=True,
        ).values_list("kind", flat=True)
    )
    return {ConsentKind.PROCTORING, ConsentKind.RECORDING} <= kinds


# ------------------------------------------------------------------ paper


def pick_questions(test, rng: random.Random) -> list[Question]:
    pool = Question.objects.filter(company_id=test.company_id, is_active=True)
    if test.topics:
        pool = pool.filter(topic__in=test.topics)
    picked: list[Question] = []
    for difficulty, count in (test.counts_by_difficulty or {}).items():
        ids = list(pool.filter(difficulty=difficulty).values_list("id", flat=True))
        if len(ids) < int(count):
            raise TestError(
                "not_enough_questions",
                f"The question bank has {len(ids)} {difficulty} questions; the test needs {count}.",
                409,
            )
        picked += list(Question.objects.filter(pk__in=rng.sample(ids, int(count))))
    rng.shuffle(picked)
    return picked


@transaction.atomic
def start(attempt) -> TestAttempt:
    attempt = (
        TestAttempt.objects.select_for_update().select_related("invite__test").get(pk=attempt.pk)
    )
    if attempt.status == S.IN_PROGRESS:
        return attempt  # reload of the page: same paper, same deadline
    if attempt.status in FINISHED:
        raise TestError("test_finished", "This test is already finished.", 409)
    problems = precheck_problems(getattr(attempt, "precheck", None))
    if problems:
        raise TestError("precheck_failed", " ".join(problems), 409)
    if not has_consent(attempt):
        raise TestError("consent_required", "Accept the test rules and the recording first.", 409)
    test = attempt.invite.test
    rng = random.SystemRandom()  # a different paper and order for every candidate
    questions = pick_questions(test, rng)
    AttemptQuestion.objects.bulk_create(
        AttemptQuestion(
            company_id=attempt.company_id,
            attempt=attempt,
            question=q,
            order=i,
            option_order=rng.sample(range(len(q.options)), len(q.options)) if q.options else [],
        )
        for i, q in enumerate(questions, 1)
    )
    now = timezone.now()
    attempt.status = S.IN_PROGRESS
    attempt.started_at = now
    attempt.deadline_at = now + timedelta(minutes=test.duration_min)
    attempt.max_score = sum(Decimal(q.marks) for q in questions)
    attempt.save()
    _event(attempt, "aptitude_started", f"Aptitude test started: {test.name}")
    return attempt


def paper(attempt) -> list[dict]:
    """Questions as the candidate sees them: shuffled options, no answers."""
    rows = attempt.questions.select_related("question").order_by("order")
    answered = {a.question_id: a for a in attempt.answers.all()}
    out = []
    for aq in rows:
        q = aq.question
        given = answered.get(q.pk)
        out.append(
            {
                "id": q.pk,
                "order": aq.order,
                "kind": q.kind,
                "topic": q.topic,
                "text": q.text,
                "options": [q.options[i] for i in aq.option_order],
                "marks": q.marks,
                "answered": given is not None and given.answer is not None,
            }
        )
    return out


# ------------------------------------------------------------------ during the test


def _check_live(attempt) -> None:
    if attempt.status == S.FROZEN:
        raise TestError("test_frozen", "The test is frozen and waiting for review.", 409)
    if attempt.status == S.TERMINATED:
        raise TestError("test_terminated", "The test was ended after 3 violations.", 409)
    if attempt.status == S.EXPIRED:
        raise TestError("time_over", "Time is over; your answers were submitted.", 409)
    if attempt.status != S.IN_PROGRESS:
        raise TestError("not_in_progress", "The test is not in progress.", 409)
    if timezone.now() > attempt.deadline_at + GRACE:
        raise TestError("time_over", "Time is over; your answers were submitted.", 409)


def _expire_if_overdue(attempt) -> None:
    """Outside any transaction, so the auto-submit is kept even though the call is refused."""
    current = TestAttempt.objects.get(pk=attempt.pk)
    if current.status == S.IN_PROGRESS and timezone.now() > current.deadline_at + GRACE:
        finish(current, status=S.EXPIRED)


def _to_original(aq: AttemptQuestion, value):
    """Displayed option positions -> original option indexes (MCQ); numbers unchanged."""
    q = aq.question
    if q.kind == QuestionKind.NUMERIC:
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise TestError("invalid_answer", "Enter a number.") from exc
    picks = value if isinstance(value, list) else [value]
    try:
        original = sorted({aq.option_order[int(i)] for i in picks})
    except (TypeError, ValueError, IndexError) as exc:
        raise TestError("invalid_answer", "Choose one of the options.") from exc
    if q.kind == QuestionKind.MCQ_SINGLE and len(original) != 1:
        raise TestError("invalid_answer", "Choose exactly one option.")
    return original


def save_answer(attempt, *, question_id: int, value, time_ms: int = 0) -> Answer:
    _expire_if_overdue(attempt)
    with transaction.atomic():
        return _save_answer(attempt, question_id=question_id, value=value, time_ms=time_ms)


def _save_answer(attempt, *, question_id: int, value, time_ms: int) -> Answer:
    attempt = TestAttempt.objects.select_for_update().get(pk=attempt.pk)
    _check_live(attempt)
    aq = attempt.questions.select_related("question").filter(question_id=question_id).first()
    if aq is None:
        raise TestError("not_in_paper", "This question is not in your test.", 404)
    stored = None if value is None else _to_original(aq, value)
    answer, _ = Answer.objects.update_or_create(
        attempt=attempt,
        question_id=question_id,
        defaults={
            "company_id": attempt.company_id,
            "answer": stored,
            "time_ms": min(max(int(time_ms or 0), 0), 6 * 60 * 60 * 1000),
            "answered_at": timezone.now(),
        },
    )
    return answer


def violation_points(company, kind: str) -> int:
    table = get_setting(company, "proctoring.violation_points") or {}
    return int(table.get(kind, 10))


def record_violation(attempt, *, kind: str, occurred_at=None, detail: dict | None = None):
    """Server-side 3-strike machine. Returns (violation, action) where action is
    warning | final_warning | frozen | terminated."""
    if kind not in ViolationKind.values:
        raise TestError("invalid_kind", "Unknown violation type.")
    _expire_if_overdue(attempt)
    with transaction.atomic():
        return _record_violation(attempt, kind=kind, occurred_at=occurred_at, detail=detail)


def _record_violation(attempt, *, kind, occurred_at, detail):
    attempt = TestAttempt.objects.select_for_update().select_related("company").get(pk=attempt.pk)
    _check_live(attempt)
    now = timezone.now()
    when = occurred_at if occurred_at and occurred_at <= now else now
    attempt.strikes += 1
    points = violation_points(attempt.company, kind)
    violation = Violation.objects.create(
        company_id=attempt.company_id,
        attempt=attempt,
        kind=kind,
        points=points,
        strike_no=attempt.strikes,
        occurred_at=when,
        detail=detail or {},
    )
    total = sum(attempt.violations.values_list("points", flat=True))
    attempt.integrity_score = max(0, 100 - total)
    attempt.review_status = R.PENDING
    action = STRIKE_ACTIONS.get(attempt.strikes)
    attempt.save(update_fields=["strikes", "integrity_score", "review_status", "updated_at"])
    if action is None:  # third strike
        terminate = get_setting(attempt.company, "proctoring.third_strike_action") == "terminate"
        attempt.remaining_seconds = max(0, int((attempt.deadline_at - now).total_seconds()))
        attempt.save(update_fields=["remaining_seconds", "updated_at"])
        finish(attempt, status=S.TERMINATED if terminate else S.FROZEN)
        action = "terminated" if terminate else "frozen"
    return violation, action


# ------------------------------------------------------------------ marking and outcome


def is_correct(question: Question, given) -> bool:
    if given is None:
        return False
    if question.kind == QuestionKind.NUMERIC:
        expected = question.answer
        tolerance = 0.0
        if isinstance(expected, dict):
            tolerance = float(expected.get("tolerance", 0))
            expected = expected.get("value")
        try:
            return abs(float(given) - float(expected)) <= max(tolerance, 1e-9)
        except (TypeError, ValueError):
            return False
    expected = question.answer if isinstance(question.answer, list) else [question.answer]
    return sorted(int(x) for x in expected) == sorted(int(x) for x in given)


def mark(attempt) -> None:
    answers = {a.question_id: a for a in attempt.answers.select_related("question")}
    score = Decimal("0")
    for aq in attempt.questions.select_related("question"):
        a = answers.get(aq.question_id)
        if a is None:
            continue
        a.is_correct = is_correct(aq.question, a.answer)
        a.marks_awarded = Decimal(aq.question.marks) if a.is_correct else Decimal("0")
        a.save(update_fields=["is_correct", "marks_awarded", "updated_at"])
        score += a.marks_awarded
    attempt.score = score
    max_score = attempt.max_score or Decimal("0")
    attempt.percent = (score * 100 / max_score).quantize(Decimal("0.01")) if max_score else 0


@transaction.atomic
def finish(attempt, *, status: str = S.SUBMITTED) -> TestAttempt:
    attempt = (
        TestAttempt.objects.select_for_update().select_related("invite__test").get(pk=attempt.pk)
    )
    if attempt.status in FINISHED:
        return attempt
    attempt.status = status
    attempt.submitted_at = min(timezone.now(), attempt.deadline_at or timezone.now())
    mark(attempt)
    if attempt.strikes == 0:
        attempt.review_status = R.NOT_REQUIRED
    attempt.save()
    labels = {
        S.SUBMITTED: "submitted",
        S.EXPIRED: "time over",
        S.FROZEN: "frozen (3rd violation)",
        S.TERMINATED: "ended (3rd violation)",
    }
    _event(
        attempt,
        "aptitude_finished",
        f"Aptitude test {labels[status]}: {attempt.percent}% · integrity {attempt.integrity_score}",
        {
            "attempt_id": attempt.pk,
            "percent": float(attempt.percent or 0),
            "integrity_score": attempt.integrity_score,
            "strikes": attempt.strikes,
        },
    )
    decide(attempt)
    return attempt


def passes(attempt) -> bool:
    return attempt.percent is not None and attempt.percent > attempt.invite.test.pass_percent


def decide(attempt, *, actor=None) -> str:
    """Move the application. Flagged attempts wait for review; nobody is rejected before it."""
    app = attempt.invite.application
    app.refresh_from_db()
    if attempt.review_status == R.PENDING:
        attempt.passed = None
        attempt.save(update_fields=["passed", "updated_at"])
        if app.status != CandidateStatus.UNDER_INTEGRITY_REVIEW:
            change_status(app, CandidateStatus.UNDER_INTEGRITY_REVIEW, actor=actor)
        return "review"
    if attempt.review_status == R.MALPRACTICE:
        attempt.passed = False
        attempt.save(update_fields=["passed", "updated_at"])
        change_status(
            app,
            CandidateStatus.REJECTED,
            actor=actor,
            reason=f"Aptitude test: malpractice ({attempt.review_reason})",
        )
        return "rejected"
    attempt.passed = passes(attempt)
    attempt.save(update_fields=["passed", "updated_at"])
    test = attempt.invite.test
    if attempt.passed:
        change_status(app, CandidateStatus.APTITUDE_PASSED, actor=actor)
        from apps.interviews.tasks import create_round1

        transaction.on_commit(lambda: create_round1.delay(app.pk))
        return "passed"
    change_status(
        app,
        CandidateStatus.REJECTED,
        actor=actor,
        reason=f"Aptitude score {attempt.percent}% (pass mark: above {test.pass_percent}%)",
    )
    return "failed"


@transaction.atomic
def review(
    attempt, *, decision: str, reason: str, actor, resume: bool = False, request=None
) -> TestAttempt:
    attempt = (
        TestAttempt.objects.select_for_update().select_related("invite__test").get(pk=attempt.pk)
    )
    if attempt.review_status != R.PENDING:
        raise TestError("not_pending", "This test is not waiting for review.", 409)
    if attempt.status not in FINISHED:
        raise TestError("still_running", "Review the test after it has ended.", 409)
    reason = (reason or "").strip()
    if not reason:
        raise TestError("reason_required", "Write the reason for your decision.")
    if decision not in (R.VALID, R.MALPRACTICE):
        raise TestError("invalid_decision", "Choose Valid or Malpractice.")
    kinds = set(attempt.violations.values_list("kind", flat=True))
    if decision == R.MALPRACTICE and kinds <= {ViolationKind.LOOKING_AWAY}:
        raise TestError(
            "eye_movement_only",
            "A candidate cannot be rejected only for eye movement (brief §6.2).",
        )
    if resume and (decision != R.VALID or attempt.status != S.FROZEN):
        raise TestError("cannot_resume", "Only a frozen test marked Valid can be resumed.")
    attempt.review_status = decision
    attempt.review_reason = reason
    attempt.reviewed_by, attempt.reviewed_at = actor, timezone.now()
    log_event(
        company=attempt.company_id,
        actor=actor,
        action="proctoring.review",
        obj=attempt,
        changes={
            "decision": decision,
            "resume": resume,
            "strikes": attempt.strikes,
            "integrity_score": attempt.integrity_score,
        },
        reason=reason,
        request=request,
    )
    if resume:
        attempt.status = S.IN_PROGRESS
        attempt.deadline_at = timezone.now() + timedelta(seconds=attempt.remaining_seconds or 0)
        attempt.submitted_at = None
        attempt.save()
        _event(
            attempt,
            "aptitude_resumed",
            "Recruiter let the candidate resume the test",
            {"attempt_id": attempt.pk},
            actor=actor,
        )
        return attempt
    attempt.save()
    decide(attempt, actor=actor)
    return attempt


def expire_overdue() -> int:
    overdue = TestAttempt.objects.filter(
        status=S.IN_PROGRESS, deadline_at__lt=timezone.now() - GRACE
    ).values_list("pk", flat=True)
    for pk in list(overdue):
        finish(TestAttempt.objects.get(pk=pk), status=S.EXPIRED)
    return len(overdue)


# ------------------------------------------------------------------ report


def report(attempt) -> dict:
    answers = {a.question_id: a for a in attempt.answers.all()}
    rows, counts = [], {"correct": 0, "wrong": 0, "skipped": 0}
    for aq in attempt.questions.select_related("question").order_by("order"):
        q, a = aq.question, answers.get(aq.question_id)
        state = (
            "skipped" if a is None or a.answer is None else "correct" if a.is_correct else "wrong"
        )
        counts[state] += 1
        rows.append(
            {
                "order": aq.order,
                "question_id": q.pk,
                "topic": q.topic,
                "difficulty": q.difficulty,
                "text": q.text,
                "result": state,
                "given": a.answer if a else None,
                "correct_answer": q.answer,
                "marks": float(a.marks_awarded) if a else 0.0,
                "time_ms": a.time_ms if a else 0,
            }
        )
    test = attempt.invite.test
    return {
        "attempt_id": attempt.pk,
        "test": test.name,
        "candidate_id": attempt.invite.application.candidate_id,
        "application_id": attempt.invite.application_id,
        "status": attempt.status,
        "started_at": attempt.started_at,
        "submitted_at": attempt.submitted_at,
        "score": float(attempt.score) if attempt.score is not None else None,
        "max_score": float(attempt.max_score) if attempt.max_score is not None else None,
        "percent": float(attempt.percent) if attempt.percent is not None else None,
        "pass_percent": test.pass_percent,
        "passed": attempt.passed,
        "integrity_score": attempt.integrity_score,
        "strikes": attempt.strikes,
        "review_status": attempt.review_status,
        "review_reason": attempt.review_reason,
        "counts": counts,
        "questions": rows,
        "violations": [
            {
                "id": v.pk,
                "kind": v.kind,
                "label": ViolationKind(v.kind).label,
                "points": v.points,
                "strike_no": v.strike_no,
                "occurred_at": v.occurred_at,
                "has_clip": bool(v.clip_path) and not v.clip_deleted_at,
                "has_screenshot": bool(v.screenshot_path) and not v.clip_deleted_at,
            }
            for v in attempt.violations.order_by("occurred_at", "id")
        ],
    }


def _event(attempt, kind, title, payload=None, actor=None):
    app = attempt.invite.application
    TimelineEvent.objects.create(
        company_id=attempt.company_id,
        candidate_id=app.candidate_id,
        application=app,
        kind=kind,
        title=title,
        payload=payload or {"attempt_id": attempt.pk},
        actor=actor,
    )
