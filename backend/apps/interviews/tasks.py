"""Interview tasks (ids only through Redis)."""

from __future__ import annotations

import logging

from celery import shared_task

log = logging.getLogger(__name__)


@shared_task(acks_late=True)
def create_round1(application_id: int) -> int | None:
    """After Aptitude passed: a Round 1 (AI) interview waiting for the candidate's slot, and an
    email asking them to pick one (portal or chatbot: "book a slot")."""
    from django.conf import settings
    from django.db import transaction

    from apps.candidates.models import TimelineEvent
    from apps.interviews.models import Interview, InterviewKind, InterviewRound, InterviewStatus
    from apps.jobs.models import Application
    from apps.platform.messaging import send_message
    from apps.platform.messaging.service import TemplateNotFound

    with transaction.atomic():
        app = (
            Application.objects.select_for_update()
            .select_related("candidate", "job__company")
            .get(pk=application_id)
        )
        existing = Interview.objects.filter(application=app, round=InterviewRound.ROUND1).first()
        if existing:
            return existing.pk
        interview = Interview.objects.create(
            company_id=app.company_id,
            application=app,
            round=InterviewRound.ROUND1,
            kind=InterviewKind.AI,
            status=InterviewStatus.PENDING_SLOT,
        )
        TimelineEvent.objects.create(
            company_id=app.company_id,
            candidate_id=app.candidate_id,
            application=app,
            kind="round1_created",
            title="Round 1 (AI interview) waiting for the candidate's slot",
            payload={"interview_id": interview.pk},
        )
        try:
            send_message(
                app.job.company,
                channel="email",
                to=app.candidate.email,
                template_code="round1_pick_slot",
                context={
                    "name": app.candidate.full_name,
                    "job_title": app.job.title,
                    "portal_url": f"{settings.CAREER_SITE_URL}/portal/interviews/{interview.pk}",
                },
                related=app,
            )
        except TemplateNotFound:
            log.warning("round1_pick_slot template missing for company %s", app.company_id)
    return interview.pk


@shared_task(bind=True, max_retries=3, default_retry_delay=60, acks_late=True)
def sync_calendar(self, interview_id: int) -> str:
    from apps.interviews.models import Interview
    from apps.interviews.services import calendar

    itv = Interview.objects.select_related(
        "application__job__company", "application__candidate", "interviewer"
    ).get(pk=interview_id)
    if not itv.scheduled_at:
        return "not_scheduled"
    try:
        result = calendar.upsert_event(itv)
    except calendar.CalendarError as exc:
        log.warning("calendar sync failed for interview %s: %s", interview_id, exc)
        raise self.retry(exc=exc) from exc
    if result is None:
        return "no_calendar"
    provider = calendar._config(itv.application.job.company)[0]
    updates = {"calendar_event_id": result.event_id, "calendar_provider": provider}
    if result.meeting_link and not itv.meeting_link:
        updates["meeting_link"] = result.meeting_link
    Interview.objects.filter(pk=itv.pk).update(**updates)
    return "synced"


@shared_task(acks_late=True)
def delete_calendar_event(interview_id: int) -> str:
    from apps.interviews.models import Interview
    from apps.interviews.services import calendar

    itv = Interview.objects.select_related("application__job__company").get(pk=interview_id)
    if not itv.calendar_event_id:
        return "none"
    try:
        calendar.delete_event(itv)
    except calendar.CalendarError as exc:
        log.warning("calendar delete failed for interview %s: %s", interview_id, exc)
        return "failed"
    Interview.objects.filter(pk=itv.pk).update(calendar_event_id="", calendar_provider="")
    return "deleted"


@shared_task
def send_interview_reminders() -> dict:
    from apps.interviews.services.booking import send_reminders

    return send_reminders()


@shared_task
def detect_interview_no_shows() -> int:
    from apps.interviews.services.booking import detect_no_shows

    return detect_no_shows()
