from __future__ import annotations

import logging

from celery import shared_task
from django.utils import timezone

from apps.platform.models import MessageLog, MessageStatus

from .providers import OutgoingMessage, ProviderError, get_provider

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    autoretry_for=(ProviderError,),
    retry_backoff=30,
    retry_backoff_max=600,
    max_retries=3,
)
def deliver_message(self, log_id: int, variables: dict | None = None) -> str:
    log = MessageLog.objects.select_related("template").get(pk=log_id)
    if log.status in (MessageStatus.SENT, MessageStatus.DELIVERED):
        return log.status  # idempotent on retry / duplicate delivery

    provider = get_provider(log.channel)
    variables = {k: v for k, v in (variables or {}).items() if isinstance(v, (str, int, float))}
    message = OutgoingMessage(
        channel=log.channel,
        to=log.to_address,
        subject=log.subject,
        body=log.body,
        provider_template_id=log.template.provider_template_id if log.template else "",
        variables=variables,
    )
    MessageLog.objects.filter(pk=log.pk).update(attempts=log.attempts + 1)
    try:
        result = provider.send(message)
    except ProviderError as exc:
        final = self.request.retries >= self.max_retries
        MessageLog.objects.filter(pk=log.pk).update(
            provider=provider.name,
            error=str(exc)[:2000],
            status=MessageStatus.FAILED if final else MessageStatus.QUEUED,
        )
        raise
    except Exception as exc:  # permanent failure: record and stop
        logger.exception("Message %s failed permanently", log.pk)
        MessageLog.objects.filter(pk=log.pk).update(
            provider=provider.name, error=str(exc)[:2000], status=MessageStatus.FAILED
        )
        return MessageStatus.FAILED

    MessageLog.objects.filter(pk=log.pk).update(
        provider=result.provider,
        provider_message_id=result.provider_message_id,
        status=MessageStatus.SENT,
        sent_at=timezone.now(),
        error="",
    )
    return MessageStatus.SENT
