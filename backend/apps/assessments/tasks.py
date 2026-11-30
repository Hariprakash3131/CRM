"""Round 2 tasks (ids only through Redis)."""

from __future__ import annotations

from celery import shared_task

FINALIZE_WAIT_S = 5
FINALIZE_TRIES = 24  # ~2 minutes for the last Judge0 runs to finish


@shared_task(acks_late=True)
def evaluate_submission(submission_id: int) -> str:
    from apps.assessments.services.round2 import evaluate

    return evaluate(submission_id)


@shared_task(acks_late=True)
def finalize_round2(attempt_id: int, tries: int = 0) -> str:
    from apps.assessments.models import AssessmentAttempt
    from apps.assessments.services.round2 import finalize, pending_submissions

    attempt = AssessmentAttempt.objects.get(pk=attempt_id)
    if pending_submissions(attempt) and tries < FINALIZE_TRIES:
        finalize_round2.apply_async((attempt_id, tries + 1), countdown=FINALIZE_WAIT_S)
        return "waiting"
    report = finalize(attempt_id)
    return f"report {report.pk}"


@shared_task
def expire_overdue_round2() -> int:
    from apps.assessments.services.round2 import expire_overdue

    return expire_overdue()
