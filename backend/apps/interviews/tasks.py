"""Interview tasks. P7 creates the Round 1 interview waiting for a slot; P8 adds calendar sync,
reminders and the no-show rule."""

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
                    "portal_url": f"{settings.CAREER_SITE_URL}/portal/interviews",
                },
                related=app,
            )
        except TemplateNotFound:
            log.warning("round1_pick_slot template missing for company %s", app.company_id)
    return interview.pk
