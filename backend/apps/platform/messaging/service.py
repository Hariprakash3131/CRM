from __future__ import annotations

from typing import Any

from django.db import transaction
from django.template import Context, Engine

from apps.platform.models import Channel, MessageLog, MessageTemplate
from common.hashing import hmac_hash, mask_email, mask_phone, normalize_email, normalize_phone

_engine = Engine(autoescape=False)


class TemplateNotFound(Exception):
    pass


def render(text: str, context: dict[str, Any]) -> str:
    return _engine.from_string(text).render(Context(context))


def find_template(company, code: str, channel: str, language: str = "en") -> MessageTemplate:
    qs = MessageTemplate.objects.for_company(company).filter(
        code=code, channel=channel, is_active=True
    )
    template = qs.filter(language=language).first() or qs.filter(language="en").first()
    if template is None:
        raise TemplateNotFound(f"No active template {code}/{channel} for this company")
    return template


def _normalise_recipient(channel: str, to: str) -> tuple[str, str]:
    if channel == Channel.EMAIL:
        address = normalize_email(to)
        return address, mask_email(address)
    address = normalize_phone(to)
    return address, mask_phone(address)


def send_message(
    company,
    *,
    channel: str,
    to: str,
    template_code: str,
    context: dict[str, Any] | None = None,
    language: str = "en",
    related: Any = None,
    provider_variables: dict[str, Any] | None = None,
) -> MessageLog:
    """Render the company's template, log it (encrypted) and queue delivery after commit.

    Only the log id travels through Celery/Redis; the rendered body (which may hold an OTP) stays
    encrypted in message_logs. `provider_variables` are for MSG91 / WhatsApp approved templates
    and must not contain secrets."""
    from .tasks import deliver_message

    context = {"company": getattr(company, "name", ""), **(context or {})}
    template = find_template(company, template_code, channel, language)
    address, masked = _normalise_recipient(channel, to)
    log = MessageLog.objects.create(
        company=company,
        template=template,
        channel=channel,
        to_address=address,
        to_hash=hmac_hash(address, purpose=f"msg:{channel}"),
        to_masked=masked,
        subject=render(template.subject, context)[:255],
        body=render(template.body, context),
        related_type=related._meta.model_name if related is not None else "",
        related_id=getattr(related, "pk", None),
    )
    variables = provider_variables or None
    transaction.on_commit(lambda: deliver_message.delay(log.pk, variables))
    return log


def send_email(company, *, to: str, template_code: str, **kwargs) -> MessageLog:
    return send_message(
        company, channel=Channel.EMAIL, to=to, template_code=template_code, **kwargs
    )


def send_sms(company, *, to: str, template_code: str, **kwargs) -> MessageLog:
    return send_message(company, channel=Channel.SMS, to=to, template_code=template_code, **kwargs)


def send_whatsapp(company, *, to: str, template_code: str, **kwargs) -> MessageLog:
    return send_message(
        company, channel=Channel.WHATSAPP, to=to, template_code=template_code, **kwargs
    )
