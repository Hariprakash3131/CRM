"""Agency clients: portal users, job requests → jobs, candidate sharing, client decisions."""

from __future__ import annotations

from django.db import transaction

from apps.candidates.models import TimelineEvent
from apps.candidates.services.status import change_status
from apps.hiring.models import CandidateShare, Client, ClientFeedback, ClientUser, JobRequest
from apps.jobs.models import Job
from apps.jobs.services.jobs import unique_slug
from apps.platform.models import Role, User, UserRole, UserType
from apps.platform.services.audit import log_event
from apps.platform.services.notifications import notify
from common.hashing import email_hash
from common.statuses import MAIN_FLOW, CandidateStatus

SHAREABLE_FROM = MAIN_FLOW.index(CandidateStatus.SHORTLISTED)
SHAREABLE_UNTIL = MAIN_FLOW.index(CandidateStatus.HR_INTERVIEW)
D = ClientFeedback.Decision


class HiringError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def client_of(user) -> Client | None:
    link = ClientUser.objects.filter(user=user).select_related("client").first()
    return link.client if link and link.client.is_active else None


@transaction.atomic
def add_client_user(client: Client, *, email: str, full_name: str, actor) -> User:
    exists = User.objects.filter(
        company_id=client.company_id, user_type=UserType.CLIENT, email_hash=email_hash(email)
    ).exists()
    if exists:
        raise HiringError("duplicate", "A client user with this email already exists.", 409)
    user = User.objects.create_user(
        company=client.company, email=email, full_name=full_name, user_type=UserType.CLIENT
    )
    role = Role.objects.get(company_id=client.company_id, name="Client", is_system=True)
    UserRole.objects.create(company_id=client.company_id, user=user, role=role)
    ClientUser.objects.create(company_id=client.company_id, client=client, user=user)
    log_event(
        company=client.company_id,
        actor=actor,
        action="client_user.create",
        obj=user,
        changes={"client": client.pk},
    )
    return user


@transaction.atomic
def convert_request(req: JobRequest, *, actor) -> Job:
    """A client's job request becomes a draft job owned by the recruiter who converts it."""
    req = JobRequest.objects.select_for_update().select_related("client__company").get(pk=req.pk)
    if req.status != JobRequest.Status.NEW:
        raise HiringError("not_new", "This request was already handled.", 409)
    skills = [
        {"name": s if isinstance(s, str) else s.get("name", ""), "required": True}
        for s in (req.skills or [])
    ]
    job = Job.objects.create(
        company_id=req.company_id,
        client=req.client,
        title=req.title,
        slug=unique_slug(req.client.company, req.title),
        description=req.description,
        skills=[s for s in skills if s["name"]],
        openings=req.openings,
        salary_min=req.budget_min,
        salary_max=req.budget_max,
        owner=actor,
    )
    req.status, req.job = JobRequest.Status.CONVERTED, job
    req.save(update_fields=["status", "job", "updated_at"])
    log_event(
        company=req.company_id,
        actor=actor,
        action="job_request.convert",
        obj=req,
        changes={"job": job.pk},
    )
    return job


@transaction.atomic
def share(application, *, actor, note: str = "") -> CandidateShare:
    job = application.job
    if job.client_id is None:
        raise HiringError("not_agency_job", "Only candidates of client jobs can be shared.")
    in_window = application.status in MAIN_FLOW and (
        SHAREABLE_FROM <= MAIN_FLOW.index(application.status) < SHAREABLE_UNTIL
    )
    if not in_window:
        raise HiringError("not_shareable", "Share candidates after shortlisting, before HR.", 409)
    obj, created = CandidateShare.objects.get_or_create(
        company_id=application.company_id,
        application=application,
        client_id=job.client_id,
        defaults={"shared_by": actor, "note": note},
    )
    if not created:
        raise HiringError("already_shared", "Already shared with the client.", 409)
    TimelineEvent.objects.create(
        company_id=application.company_id,
        candidate_id=application.candidate_id,
        application=application,
        kind="shared_with_client",
        title=f"Shared with client {job.client.name}",
        payload={"share_id": obj.pk},
        actor=actor,
    )
    for link in ClientUser.objects.filter(client_id=job.client_id).select_related("user"):
        notify(
            link.user,
            kind="candidate_shared",
            title=f"New candidate for {job.title}",
            link=f"/client/candidates/{obj.pk}",
        )
    return obj


@transaction.atomic
def client_decision(
    share_obj: CandidateShare, *, decision: str, comment: str, actor
) -> ClientFeedback:
    comment = (comment or "").strip()
    if decision in (D.REJECTED, D.COMMENT) and not comment:
        raise HiringError("comment_required", "Write a comment for the recruiter.")
    app = share_obj.application
    app.refresh_from_db()
    if decision != D.COMMENT and app.status != CandidateStatus.ROUND2_PASSED:
        raise HiringError("not_ready", "The candidate is not waiting for your decision.", 409)
    fb = ClientFeedback.objects.create(
        company_id=share_obj.company_id,
        share=share_obj,
        author=actor,
        decision=decision,
        comment=comment,
    )
    log_event(
        company=share_obj.company_id,
        actor=actor,
        action=f"client.{decision}",
        obj=app,
        reason=comment,
    )
    if decision == D.APPROVED:
        change_status(app, CandidateStatus.CLIENT_APPROVED, actor=actor, reason=comment)
    elif decision == D.REJECTED:
        change_status(
            app, CandidateStatus.REJECTED, actor=actor, reason=f"Client rejected: {comment}"
        )
    else:
        TimelineEvent.objects.create(
            company_id=app.company_id,
            candidate_id=app.candidate_id,
            application=app,
            kind="client_comment",
            title="Client comment",
            payload={"comment": comment},
            actor=actor,
        )
    if app.owner_id:
        notify(
            app.owner,
            kind="client_feedback",
            title=f"Client {decision}: {app.candidate.full_name}",
            body=comment[:500],
            link=f"/candidates/{app.candidate_id}",
        )
    return fb
