"""Celery tasks for M2. Arguments are ids only (no PII through Redis)."""

from __future__ import annotations

import logging

from celery import shared_task
from django.utils import timezone

log = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30, acks_late=True)
def process_bulk_item(self, item_id: int) -> str:
    from apps.jobs.services.intake import process_bulk_item as run

    return run(item_id)


@shared_task
def poll_application_mailboxes() -> dict:
    """Beat: read new application emails for every company with an enabled mailbox."""
    from apps.jobs.mailbox import ImapMailbox
    from apps.jobs.services.intake import ingest_email
    from apps.platform.models import Integration, IntegrationKind

    done: dict[int, int] = {}
    mailboxes = Integration.objects.filter(
        kind=IntegrationKind.APP_MAILBOX, is_enabled=True
    ).select_related("company")
    for integration in mailboxes:
        count = 0
        try:
            for message, mark_seen in ImapMailbox(integration.config).fetch_unseen():
                ingest_email(integration.company, message)
                mark_seen()
                count += 1
            integration.status = "ok"
            integration.last_checked_at = timezone.now()
        except Exception as exc:  # one broken mailbox must not stop the others
            log.warning("mailbox poll failed for company %s: %s", integration.company_id, exc)
            integration.status = "error"
        integration.save(update_fields=["status", "last_checked_at", "updated_at"])
        done[integration.company_id] = count
    return done
