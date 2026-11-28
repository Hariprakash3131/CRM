"""Job life cycle (brief §5): Draft → Pending approval → Open → On hold → Closed (filled/cancelled).

The server is the authority (rule 6): views call these functions; nothing else changes
`Job.status`. Approval is done by anyone holding `jobs.approve` for that job (HR Manager with
scope all, or the agency client with scope assigned); approving publishes the job.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.jobs.models import Job, JobApproval, JobRound
from apps.platform.services.audit import log_event
from apps.platform.services.notifications import notify
from common.statuses import JobCloseReason, JobStatus

S = JobStatus

# from-status -> allowed to-statuses. Approve/reject are the only ways out of pending approval.
TRANSITIONS: dict[str, set[str]] = {
    S.DRAFT: {S.PENDING_APPROVAL, S.CLOSED},
    S.PENDING_APPROVAL: {S.OPEN, S.DRAFT},
    S.OPEN: {S.ON_HOLD, S.CLOSED},
    S.ON_HOLD: {S.OPEN, S.CLOSED},
    S.CLOSED: set(),
}
EDITABLE = {S.DRAFT, S.OPEN, S.ON_HOLD}  # pending approval is frozen while it is reviewed


class JobStateError(ValueError):
    """Carries a stable error code for the API."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def unique_slug(company, title: str, exclude_pk: int | None = None) -> str:
    base = slugify(title)[:200] or "job"
    slug, n = base, 2
    qs = Job.objects.filter(company=company)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    while qs.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def replace_rounds(job: Job, rounds: list[dict]) -> None:
    job.rounds.all().delete()
    JobRound.objects.bulk_create(
        [JobRound(company_id=job.company_id, job=job, **r) for r in rounds]
    )


def _move(job: Job, to_status: str, *, actor, action: str, reason: str = "", request=None):
    if to_status not in TRANSITIONS[job.status]:
        raise JobStateError(
            "invalid_transition",
            f"A job that is {S(job.status).label.lower()} cannot move to "
            f"{S(to_status).label.lower()}.",
        )
    before = job.status
    job.status = to_status
    job.save()
    log_event(
        company=job.company_id,
        actor=actor,
        action=f"job.{action}",
        obj=job,
        changes={"status": [before, to_status]},
        reason=reason,
        request=request,
    )
    return job


def submission_problems(job: Job) -> dict[str, str]:
    problems: dict[str, str] = {}
    if not job.description.strip():
        problems["description"] = "Add a job description."
    if not job.skills:
        problems["skills"] = "Add at least one skill."
    if job.openings < 1:
        problems["openings"] = "At least one opening is needed."
    if job.salary_min and job.salary_max and job.salary_min > job.salary_max:
        problems["salary_max"] = "Maximum salary must be at least the minimum."
    if job.max_exp_months is not None and job.max_exp_months < job.min_exp_months:
        problems["max_exp_months"] = "Maximum experience must be at least the minimum."
    return problems


@transaction.atomic
def submit(job: Job, *, actor, request=None) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    problems = submission_problems(job)
    if problems:
        err = JobStateError("job_incomplete", "Complete the job before sending it for approval.")
        err.fields = problems
        raise err
    return _move(job, S.PENDING_APPROVAL, actor=actor, action="submitted", request=request)


@transaction.atomic
def decide(job: Job, *, actor, approve: bool, comment: str = "", request=None) -> Job:
    """Approve (publish: status Open) or send back to Draft. Rejection needs a comment."""
    job = Job.objects.select_for_update().get(pk=job.pk)
    if job.status != S.PENDING_APPROVAL:
        raise JobStateError(
            "not_pending", "Only jobs pending approval can be approved or rejected."
        )
    if not approve and not comment.strip():
        raise JobStateError("reason_required", "Say why the job is sent back.")
    JobApproval.objects.create(
        company_id=job.company_id,
        job=job,
        approver=actor,
        decision=JobApproval.Decision.APPROVED if approve else JobApproval.Decision.REJECTED,
        comment=comment,
    )
    if approve:
        now = timezone.now()
        job.approved_by, job.approved_at = actor, now
        job.published_at = job.published_at or now
        _move(job, S.OPEN, actor=actor, action="approved", reason=comment, request=request)
    else:
        _move(job, S.DRAFT, actor=actor, action="rejected", reason=comment, request=request)
    if job.owner_id != actor.pk:
        verdict = "approved and published" if approve else "sent back"
        notify(
            job.owner,
            kind="job_approval",
            title=f"{job.title} was {verdict}",
            body=comment,
            link=f"/jobs/{job.pk}",
        )
    return job


@transaction.atomic
def hold(job: Job, *, actor, reason: str = "", request=None) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    if job.status != S.OPEN:
        raise JobStateError("invalid_transition", "Only open jobs can be put on hold.")
    return _move(job, S.ON_HOLD, actor=actor, action="held", reason=reason, request=request)


@transaction.atomic
def reopen(job: Job, *, actor, request=None) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    if job.status != S.ON_HOLD:
        raise JobStateError("invalid_transition", "Only jobs on hold can be reopened.")
    return _move(job, S.OPEN, actor=actor, action="reopened", request=request)


@transaction.atomic
def close(job: Job, *, actor, reason: str, note: str = "", request=None) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    if reason not in JobCloseReason.values:
        raise JobStateError("invalid_reason", "Close reason must be filled or cancelled.")
    if reason == JobCloseReason.FILLED and job.status == S.DRAFT:
        raise JobStateError("invalid_reason", "A draft job cannot be filled; cancel it instead.")
    job.close_reason = reason
    job.closed_at = timezone.now()
    return _move(
        job, S.CLOSED, actor=actor, action=f"closed_{reason}", reason=note, request=request
    )


def is_published(job: Job) -> bool:
    """Visible on the career page and job feeds, and accepting applications."""
    return job.status == S.OPEN and job.published_at is not None
