"""Slot booking shared by the chatbot (P6) and the scheduling module (P8 adds calendar sync,
reminders and the reschedule-once rule on top of this)."""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.candidates.models import TimelineEvent
from apps.interviews.models import Interview, InterviewSlot, InterviewStatus

MIN_LEAD = timedelta(hours=1)


class SlotTaken(Exception):
    pass


def waiting_interviews(candidate):
    return Interview.objects.filter(
        company_id=candidate.company_id,
        application__candidate=candidate,
        status=InterviewStatus.PENDING_SLOT,
    ).select_related("application__job")


def free_slots(interview: Interview, limit: int = 3):
    job_id = interview.application.job_id
    return list(
        InterviewSlot.objects.filter(
            company_id=interview.company_id,
            round=interview.round,
            is_booked=False,
            start_at__gte=timezone.now() + MIN_LEAD,
        )
        .filter(Q(job_id=job_id) | Q(job__isnull=True))
        .order_by("start_at")[:limit]
    )


@transaction.atomic
def book_slot(interview: Interview, slot_id: int, *, actor=None, via: str = "") -> Interview:
    interview = Interview.objects.select_for_update().get(pk=interview.pk)
    slot = (
        InterviewSlot.objects.select_for_update()
        .filter(pk=slot_id, company_id=interview.company_id)
        .first()
    )
    if (
        slot is None
        or slot.is_booked
        or slot.round != interview.round
        or interview.status != InterviewStatus.PENDING_SLOT
        or slot.start_at < timezone.now() + MIN_LEAD
    ):
        raise SlotTaken
    slot.is_booked = True
    slot.save(update_fields=["is_booked", "updated_at"])
    interview.slot = slot
    interview.scheduled_at = slot.start_at
    interview.duration_min = int((slot.end_at - slot.start_at).total_seconds() // 60) or 30
    if slot.interviewer_id:
        interview.interviewer_id = slot.interviewer_id
    interview.status = InterviewStatus.SCHEDULED
    interview.save()
    TimelineEvent.objects.create(
        company_id=interview.company_id,
        candidate_id=interview.application.candidate_id,
        application_id=interview.application_id,
        kind="interview_booked",
        title=f"Interview slot booked ({interview.get_round_display()})",
        payload={
            "interview_id": interview.pk,
            "slot_id": slot.pk,
            "via": via,
            "at": slot.start_at.isoformat(),
        },
        actor=actor,
    )
    return interview
