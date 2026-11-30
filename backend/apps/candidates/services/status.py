"""The one place that changes an application's candidate status (CLAUDE.md conventions).

Writes status_history and timeline_events in the same transaction. Transition rules (which
status may follow which, guards such as "HR feedback with a reason before Selected") are added
by the module phases (P4/P5/P7/P10) inside this function, never in views.
"""

from __future__ import annotations

from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.candidates.models import StatusHistory, TimelineEvent
from common.statuses import CandidateStatus

REASON_REQUIRED = {
    CandidateStatus.REJECTED,
    CandidateStatus.ON_HOLD,
    CandidateStatus.WITHDRAWN,
    CandidateStatus.OFFER_DECLINED,
}


class StatusChangeError(ValueError):
    pass


HR_DECISIONS = {CandidateStatus.SELECTED, CandidateStatus.REJECTED, CandidateStatus.ON_HOLD}


def _hr_guard(application, to_status: str) -> None:
    """Brief §6.3: HR must enter feedback and a reason before Selected / Rejected / On hold
    can be saved at the HR stage. Selected is only ever possible through HR feedback."""
    at_hr_stage = application.status in (CandidateStatus.HR_INTERVIEW, CandidateStatus.ON_HOLD)
    if to_status == CandidateStatus.SELECTED or (at_hr_stage and to_status in HR_DECISIONS):
        from apps.hiring.models import HRFeedback

        latest = (
            HRFeedback.objects.filter(application_id=application.pk)
            .order_by("-created_at", "-id")
            .first()
        )
        if latest is None or latest.decision != to_status or not latest.reason.strip():
            raise StatusChangeError(
                "HR feedback with a reason is required before this decision (use /hr-feedback)."
            )


@transaction.atomic
def change_status(
    application,
    to_status: str,
    *,
    actor=None,
    reason: str = "",
    at: datetime | None = None,
) -> StatusHistory:
    if to_status not in CandidateStatus.values:
        raise StatusChangeError(f"Unknown status {to_status!r}")
    if to_status in REASON_REQUIRED and not reason.strip():
        raise StatusChangeError(f"A reason is required for {to_status}")
    _hr_guard(application, to_status)
    when = at or timezone.now()
    from_status = application.status
    application.status = to_status
    application.status_reason = reason
    application.status_changed_at = when
    application.save(update_fields=["status", "status_reason", "status_changed_at", "updated_at"])

    history = StatusHistory.objects.create(
        company_id=application.company_id,
        application=application,
        from_status=from_status if from_status != to_status else "",
        to_status=to_status,
        actor=actor,
        reason=reason,
    )
    event = TimelineEvent.objects.create(
        company_id=application.company_id,
        candidate_id=application.candidate_id,
        application=application,
        kind="status_changed",
        title=f"{CandidateStatus(to_status).label}",
        payload={"from": from_status, "to": to_status, "reason": reason},
        actor=actor,
    )
    if at is not None:  # seeds / imports back-date the history
        StatusHistory.objects.filter(pk=history.pk).update(created_at=at)
        TimelineEvent.objects.filter(pk=event.pk).update(created_at=at)
    return history
