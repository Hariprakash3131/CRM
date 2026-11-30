"""Round 2 (brief §6.3): coding / debugging tasks scored by test cases in Judge0, real-time and
project tasks scored by ai_engine.score_answer against the task's rubric, AI-written
evaluation, copy-paste / tab-switch log, plagiarism check. Pass ≥ 60% (assessment setting).

Run = visible test cases only, not scored. Submit = visible + hidden cases, scored by case
weight; the last submit of each task counts. Hidden cases never leave the server.
Decision: pass with no integrity flags → Round 2 passed; anything else waits for a recruiter
(rule 4), who decides with a reason (audit logged).
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.ai_engine import service as ai
from apps.assessments import judge0
from apps.assessments.models import (
    AssessmentAttempt,
    AssessmentAttemptStatus,
    CodeIntegrityEvent,
    CodingProblem,
    PlagiarismMatch,
    Round2Report,
    Submission,
    SubmissionStatus,
    TaskKind,
)
from apps.assessments.services import plagiarism
from apps.candidates.models import TimelineEvent
from apps.candidates.services.status import change_status
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.services.audit import log_event
from apps.platform.services.notifications import notify
from common.statuses import CandidateStatus

log = logging.getLogger(__name__)
A = AssessmentAttemptStatus
CODE_KINDS = {TaskKind.CODING, TaskKind.DEBUGGING}
GRACE = timedelta(seconds=60)
MANY_PASTES = 3
MANY_TAB_SWITCHES = 5


class Round2Error(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _two(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _event(attempt, kind, title, payload=None, actor=None):
    app = attempt.application
    TimelineEvent.objects.create(
        company_id=attempt.company_id,
        candidate_id=app.candidate_id,
        application=app,
        kind=kind,
        title=title,
        payload={"attempt_id": attempt.pk, **(payload or {})},
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )


# ------------------------------------------------------------------ assign / start


@transaction.atomic
def assign(application, assessment, *, actor=None) -> AssessmentAttempt:
    if application.company_id != assessment.company_id:
        raise Round2Error("not_found", "Not found.", 404)
    if application.status != CandidateStatus.ROUND1_PASSED:
        raise Round2Error("not_eligible", "Round 2 is for candidates who passed Round 1.", 409)
    if not assessment.problems.exists():
        raise Round2Error("empty_assessment", "Add tasks to the assessment first.", 409)
    attempt, created = AssessmentAttempt.objects.get_or_create(
        company_id=application.company_id,
        application=application,
        assessment=assessment,
    )
    if not created:
        raise Round2Error("already_assigned", "This Round 2 test is already assigned.", 409)
    _event(attempt, "round2_assigned", f"Round 2 assigned: {assessment.title}", actor=actor)
    cand = application.candidate
    try:
        send_message(
            application.job.company,
            channel="email",
            to=cand.email,
            template_code="round2_invite",
            context={
                "name": cand.full_name,
                "job_title": application.job.title,
                "title": assessment.title,
                "duration": assessment.duration_min,
                "portal_url": f"{settings.CAREER_SITE_URL}/portal/round2/{attempt.pk}",
            },
            related=attempt,
        )
    except TemplateNotFound:
        log.warning("round2_invite template missing for company %s", application.company_id)
    return attempt


@transaction.atomic
def start(attempt: AssessmentAttempt) -> AssessmentAttempt:
    attempt = (
        AssessmentAttempt.objects.select_for_update()
        .select_related("assessment")
        .get(pk=attempt.pk)
    )
    if attempt.status == A.IN_PROGRESS:
        return attempt
    if attempt.status != A.NOT_STARTED:
        raise Round2Error("finished", "This test is already finished.", 409)
    now = timezone.now()
    attempt.status, attempt.started_at = A.IN_PROGRESS, now
    attempt.deadline_at = now + timedelta(minutes=attempt.assessment.duration_min)
    attempt.save()
    _event(attempt, "round2_started", f"Round 2 started: {attempt.assessment.title}")
    return attempt


def problems_for_candidate(attempt) -> list[dict]:
    langs = judge0.available_languages()
    out = []
    for p in attempt.assessment.problems.order_by("order").prefetch_related("test_cases"):
        allowed = [lang for lang in (p.allowed_languages or list(langs)) if lang in langs]
        out.append(
            {
                "id": p.pk,
                "kind": p.kind,
                "title": p.title,
                "statement": p.statement,
                "order": p.order,
                "max_score": p.max_score,
                "starter_code": p.starter_code,
                "languages": (
                    [
                        {"id": lang, "name": langs[lang]["name"], "monaco": langs[lang]["monaco"]}
                        for lang in allowed
                    ]
                    if p.kind in CODE_KINDS
                    else []
                ),
                "examples": [
                    {"input": c.input, "expected_output": c.expected_output}
                    for c in p.test_cases.all()
                    if not c.is_hidden
                ],
                "hidden_cases": sum(1 for c in p.test_cases.all() if c.is_hidden),
            }
        )
    return out


# ------------------------------------------------------------------ run / submit


def _live(attempt) -> None:
    if attempt.status != A.IN_PROGRESS:
        raise Round2Error("not_in_progress", "The test is not in progress.", 409)
    if timezone.now() > attempt.deadline_at + GRACE:
        raise Round2Error("time_over", "Time is over.", 409)


@transaction.atomic
def create_submission(
    attempt,
    problem: CodingProblem,
    *,
    final: bool,
    language_id: int = 0,
    code: str = "",
    stdin: str | None = None,
    file_path: str = "",
) -> Submission:
    attempt = AssessmentAttempt.objects.select_for_update().get(pk=attempt.pk)
    _live(attempt)
    if problem.assessment_id != attempt.assessment_id:
        raise Round2Error("not_found", "Task not found.", 404)
    if attempt.submissions.filter(
        status__in=[SubmissionStatus.QUEUED, SubmissionStatus.RUNNING]
    ).exists():
        raise Round2Error("busy", "Wait for the previous run to finish.", 429)
    if problem.kind in CODE_KINDS:
        allowed = problem.allowed_languages or list(judge0.available_languages())
        if language_id not in allowed or language_id not in judge0.available_languages():
            raise Round2Error("language", "Choose one of the languages of this task.")
        if not code.strip():
            raise Round2Error("empty", "Write some code first.")
        if len(code.encode()) > judge0.MAX_CODE_BYTES:
            raise Round2Error("too_long", "The code is too long (64 KB max).")
    else:
        if not final:
            raise Round2Error("no_run", "Written tasks are submitted, not run.")
        if not code.strip() and not file_path:
            raise Round2Error("empty", "Write your answer or attach your project.")
        prefix = f"companies/{attempt.company_id}/round2/{attempt.pk}/"
        if file_path and not file_path.startswith(prefix):
            raise Round2Error("invalid_path", "Upload the file with the upload URL first.")
        language_id = 0
    sub = Submission.objects.create(
        company_id=attempt.company_id,
        attempt=attempt,
        problem=problem,
        language_id=language_id,
        code=code,
        code_hash=hashlib.sha256(code.encode()).hexdigest(),
        is_final=final,
        file_path=file_path,
        results=[{"custom_stdin": stdin}] if stdin is not None else [],
    )
    from apps.assessments.tasks import evaluate_submission

    transaction.on_commit(lambda: evaluate_submission.delay(sub.pk))
    return sub


def evaluate(submission_id: int) -> str:
    sub = Submission.objects.select_related("problem", "attempt__application__job__company").get(
        pk=submission_id
    )
    if sub.status not in (SubmissionStatus.QUEUED,):
        return sub.status
    Submission.objects.filter(pk=sub.pk).update(status=SubmissionStatus.RUNNING)
    problem = sub.problem
    try:
        if problem.kind in CODE_KINDS:
            _evaluate_code(sub, problem)
        else:
            _evaluate_written(sub, problem)
    except judge0.Judge0Unavailable as exc:
        sub.status, sub.error = SubmissionStatus.ERROR, f"Code runner problem: {exc}"[:1000]
        sub.score = None  # never a 0 because our runner failed
        sub.save()
        return sub.status
    except ai.AIError as exc:
        sub.status, sub.error = SubmissionStatus.ERROR, f"AI scoring failed: {exc}"[:1000]
        sub.save()
        return sub.status
    sub.status = SubmissionStatus.DONE
    sub.save()
    if sub.is_final and problem.kind in CODE_KINDS:
        plagiarism.check(sub)
    return sub.status


def _evaluate_code(sub: Submission, problem: CodingProblem) -> None:
    custom = (sub.results or [{}])[0].get("custom_stdin") if sub.results else None
    cases = list(problem.test_cases.order_by("order", "id"))
    if not sub.is_final:
        cases = [c for c in cases if not c.is_hidden]
    runs = [judge0.CaseRun(c.input, c.expected_output) for c in cases]
    if custom is not None and not sub.is_final:
        runs.append(judge0.CaseRun(custom, ""))
    out = judge0.run_cases(
        sub.code,
        sub.language_id,
        runs,
        cpu_s=float(problem.time_limit_s),
        memory_kb=problem.memory_limit_kb,
    )
    results, got, total_w = [], 0, 0
    for i, r in enumerate(out):
        case = cases[i] if i < len(cases) else None
        row = {
            "case": case.pk if case else None,
            "hidden": bool(case and case.is_hidden),
            "custom": case is None,
            "passed": r.passed if case else None,
            "verdict": r.verdict,
            "time_s": r.time_s,
            "memory_kb": r.memory_kb,
            "stdout": r.stdout,
            "stderr": r.stderr,
        }
        if case is not None:
            row.update(input=case.input, expected=case.expected_output)
            total_w += case.weight
            got += case.weight if r.passed else 0
        results.append(row)
    sub.results = results
    sub.total = len(cases)
    sub.passed = sum(1 for r in results if r["passed"])
    scored = sub.is_final and total_w  # Run is feedback only, never a score
    sub.score = _two(Decimal(got) / Decimal(total_w) * problem.max_score) if scored else None


def _evaluate_written(sub: Submission, problem: CodingProblem) -> None:
    job = sub.attempt.application.job
    answer = sub.code + (
        f"\n(Project file attached: {sub.file_path.rsplit('/', 1)[-1]})" if sub.file_path else ""
    )
    outcome = ai.score_answer(
        job.company,
        question=problem.statement,
        answer=answer,
        job_title=job.title,
        expected_points=problem.rubric,
        obj=sub,
    )
    d = outcome.data
    sub.ai_result = outcome.result
    sub.score = _two(Decimal(str(d["score"])) / 100 * problem.max_score)
    sub.results = [
        {
            "ai_score": d["score"],
            "reason": d["reason"],
            "evidence": d["evidence"],
            "dimensions": d["dimensions"],
        }
    ]


def public_result(sub: Submission) -> dict:
    """What the candidate sees: hidden cases only as passed / not passed."""
    rows = []
    for r in sub.results or []:
        if "custom_stdin" in r:
            continue
        if r.get("hidden"):
            rows.append({"hidden": True, "passed": r["passed"], "verdict": r["verdict"]})
        else:
            rows.append(
                {
                    k: r.get(k)
                    for k in (
                        "hidden",
                        "custom",
                        "passed",
                        "verdict",
                        "time_s",
                        "memory_kb",
                        "input",
                        "expected",
                        "stdout",
                        "stderr",
                        "ai_score",
                        "reason",
                    )
                    if k in r
                }
            )
    return {
        "id": sub.pk,
        "problem": sub.problem_id,
        "final": sub.is_final,
        "status": sub.status,
        "passed": sub.passed,
        "total": sub.total,
        "score": float(sub.score) if sub.score is not None else None,
        "error": "The code runner had a problem; please try again." if sub.error else "",
        "results": rows,
    }


# ------------------------------------------------------------------ integrity events


def log_integrity(attempt, *, kind: str, occurred_at=None, detail=None) -> CodeIntegrityEvent:
    if attempt.status != A.IN_PROGRESS:
        raise Round2Error("not_in_progress", "The test is not in progress.", 409)
    now = timezone.now()
    when = occurred_at if occurred_at and occurred_at <= now else now
    clean = {k: v for k, v in (detail or {}).items() if k in ("chars", "problem", "lines")}
    return CodeIntegrityEvent.objects.create(
        company_id=attempt.company_id, attempt=attempt, kind=kind, occurred_at=when, detail=clean
    )


# ------------------------------------------------------------------ finish, report, review


@transaction.atomic
def finish(attempt, *, status: str = A.SUBMITTED) -> AssessmentAttempt:
    attempt = AssessmentAttempt.objects.select_for_update().get(pk=attempt.pk)
    if attempt.status != A.IN_PROGRESS:
        raise Round2Error("not_in_progress", "The test is not in progress.", 409)
    attempt.status = status
    attempt.submitted_at = min(timezone.now(), attempt.deadline_at)
    attempt.save()
    from apps.assessments.tasks import finalize_round2

    transaction.on_commit(lambda: finalize_round2.delay(attempt.pk))
    return attempt


def pending_submissions(attempt) -> bool:
    return attempt.submissions.filter(
        status__in=[SubmissionStatus.QUEUED, SubmissionStatus.RUNNING]
    ).exists()


def finalize(attempt_id: int) -> Round2Report:
    attempt = AssessmentAttempt.objects.select_related(
        "assessment", "application__job__company", "application__candidate"
    ).get(pk=attempt_id)
    if hasattr(attempt, "report"):
        return attempt.report
    problems = list(attempt.assessment.problems.order_by("order"))
    finals = {}
    for sub in attempt.submissions.filter(is_final=True).order_by("created_at", "id"):
        finals.setdefault(sub.problem_id, []).append(sub)
    per_task, tasks_for_ai, runner_errors = [], [], 0
    weighted, weights = Decimal(0), Decimal(0)
    for p in problems:
        subs = finals.get(p.pk, [])
        done = [s for s in subs if s.status == SubmissionStatus.DONE]
        last = done[-1] if done else None
        if subs and not done:
            runner_errors += 1
        frac = (last.score / p.max_score) if last and last.score is not None else Decimal(0)
        weighted += frac * p.weight
        weights += p.weight
        per_task.append(
            {
                "problem": p.pk,
                "title": p.title,
                "kind": p.kind,
                "weight": p.weight,
                "score": float(last.score) if last and last.score is not None else 0.0,
                "max_score": p.max_score,
                "tests_passed": last.passed if last else 0,
                "tests_total": last.total if last else 0,
                "submission": last.pk if last else None,
                "language_id": last.language_id if last else None,
                "ai_reason": (
                    (last.results or [{}])[0].get("reason")
                    if last and p.kind not in CODE_KINDS
                    else None
                ),
            }
        )
        tasks_for_ai.append(
            {
                "title": p.title,
                "kind": p.kind,
                "score": per_task[-1]["score"],
                "max_score": p.max_score,
                "tests_passed": per_task[-1]["tests_passed"],
                "tests_total": per_task[-1]["tests_total"],
                "submission": (last.code[:4000] if last else ""),
            }
        )
    percent = _two(weighted / weights * 100) if weights else Decimal(0)
    passed = percent >= attempt.assessment.pass_percent
    events = {
        k: attempt.integrity_events.filter(kind=k).count() for k in CodeIntegrityEvent.Kind.values
    }
    matches = PlagiarismMatch.objects.filter(submission__attempt=attempt, flagged=True)
    flags = []
    if matches.exists():
        flags.append(
            {
                "kind": "plagiarism",
                "count": matches.count(),
                "max_similarity": float(max(m.similarity for m in matches)),
            }
        )
    if events["paste"] >= MANY_PASTES:
        flags.append({"kind": "copy_paste", "count": events["paste"]})
    if events["tab_switch"] >= MANY_TAB_SWITCHES:
        flags.append({"kind": "tab_switch", "count": events["tab_switch"]})
    if runner_errors:
        flags.append({"kind": "runner_error", "count": runner_errors})
    try:
        outcome = ai.evaluate_round2(
            attempt.application.job.company,
            job_title=attempt.application.job.title,
            tasks=tasks_for_ai,
            obj=attempt,
        )
        evaluation, ai_result = outcome.data, outcome.result
    except ai.AIError:
        evaluation = {
            "summary": "AI evaluation unavailable; scores are from the test cases.",
            "strengths": [],
            "risks": [],
            "reason": "",
            "evidence": [],
        }
        ai_result = None
    with transaction.atomic():
        attempt = AssessmentAttempt.objects.select_for_update().get(pk=attempt.pk)
        attempt.score = attempt.percent = percent
        attempt.passed = passed
        attempt.review_status = "not_required" if passed and not flags else "pending"
        attempt.save()
        report = Round2Report.objects.create(
            company_id=attempt.company_id,
            attempt=attempt,
            score=percent,
            passed=passed,
            summary=evaluation["summary"],
            ai_result=ai_result,
            details={
                "tasks": per_task,
                "events": events,
                "flags": flags,
                "pass_percent": attempt.assessment.pass_percent,
                "evaluation": evaluation,
            },
        )
        app = attempt.application
        _event(
            attempt,
            "round2_scored",
            f"Round 2: {percent}% ({'Pass' if passed else 'Fail'})"
            + (f", flags: {', '.join(f['kind'] for f in flags)}" if flags else ""),
            {"percent": float(percent), "passed": passed, "flags": flags},
        )
        if attempt.review_status == "not_required":
            change_status(app, CandidateStatus.ROUND2_PASSED)
        elif app.owner_id:
            notify(
                app.owner,
                kind="round2_review",
                title=f"Round 2 needs review: {app.candidate.full_name} ({percent}%)",
                body=", ".join(f["kind"] for f in flags) or "Below the pass mark",
                link=f"/round2/{attempt.pk}/report",
            )
    return report


@transaction.atomic
def review(attempt, *, decision: str, reason: str, actor, request=None) -> AssessmentAttempt:
    attempt = (
        AssessmentAttempt.objects.select_for_update()
        .select_related("application")
        .get(pk=attempt.pk)
    )
    if attempt.review_status != "pending":
        raise Round2Error("not_pending", "This Round 2 is not waiting for review.", 409)
    reason = (reason or "").strip()
    if not reason:
        raise Round2Error("reason_required", "Write the reason for your decision.")
    if decision not in ("pass", "fail"):
        raise Round2Error("invalid_decision", "Choose pass or fail.")
    attempt.review_status, attempt.review_reason = decision, reason
    attempt.reviewed_by, attempt.reviewed_at = actor, timezone.now()
    attempt.save()
    log_event(
        company=attempt.company_id,
        actor=actor,
        action="round2.review",
        obj=attempt,
        changes={"decision": decision, "percent": float(attempt.percent or 0)},
        reason=reason,
        request=request,
    )
    if decision == "pass":
        change_status(attempt.application, CandidateStatus.ROUND2_PASSED, actor=actor)
    else:
        change_status(
            attempt.application, CandidateStatus.REJECTED, actor=actor, reason=f"Round 2: {reason}"
        )
    return attempt


def expire_overdue() -> int:
    ids = list(
        AssessmentAttempt.objects.filter(
            status=A.IN_PROGRESS, deadline_at__lt=timezone.now() - GRACE
        ).values_list("pk", flat=True)
    )
    for pk in ids:
        try:
            finish(AssessmentAttempt.objects.get(pk=pk), status=A.EXPIRED)
        except Round2Error:
            pass
    return len(ids)
