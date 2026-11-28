"""WhatsApp inbound processing (Celery). The webhook only stores the event and returns 200."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

log = logging.getLogger(__name__)
SESSION_REUSE = timedelta(days=30)


def send_replies(session, replies: list[str]) -> None:
    from apps.platform.messaging import send_message
    from apps.platform.messaging.service import TemplateNotFound

    for text in replies:
        try:
            send_message(
                session.company,
                channel="whatsapp",
                to=session.wa_id,
                template_code="chat_reply",
                context={"text": text},
                related=session,
            )
        except TemplateNotFound:
            log.warning("chat_reply WhatsApp template missing for company %s", session.company_id)


def _session_for(company, item):
    from apps.chatbot.models import ChatChannel, ChatSession, ChatState
    from apps.chatbot.services import bot
    from common.hashing import normalize_phone, phone_hash

    wa_id = normalize_phone("+" + item.wa_id.lstrip("+"))
    session = (
        ChatSession.objects.filter(
            company=company,
            channel=ChatChannel.WHATSAPP,
            wa_id_hash=phone_hash(wa_id),
            last_message_at__gte=timezone.now() - SESSION_REUSE,
        )
        .exclude(state=ChatState.CLOSED)
        .order_by("-last_message_at", "-id")
        .first()
    )
    if session:
        return session, None
    session, turn = bot.start_session(
        company,
        channel=ChatChannel.WHATSAPP,
        language=bot._detect_script(item.text) or "en",
        wa_id=wa_id,
        profile_name=item.profile_name,
    )
    return session, turn


@shared_task(acks_late=True)
def process_whatsapp_event(event_id: int) -> int:
    from apps.chatbot import whatsapp
    from apps.chatbot.models import ChatMessage, WhatsAppEvent
    from apps.chatbot.services import bot
    from apps.jobs.services.applications import CvUpload

    event = WhatsAppEvent.objects.select_related("company").get(pk=event_id)
    if event.processed or not event.signature_ok:
        return 0
    company = event.company
    _, token = whatsapp.company_for(next(iter(whatsapp.phone_number_ids(event.raw)), ""))
    handled = 0
    for item in whatsapp.parse_payload(event.raw):
        if ChatMessage.objects.filter(
            company=company, provider_message_id=item.message_id
        ).exists():
            continue  # Meta re-delivers webhooks; handle each message once
        with transaction.atomic():
            session, greeting = _session_for(company, item)
            if greeting is not None:  # first contact: store the message, send the welcome
                ChatMessage.objects.create(
                    company=company,
                    session=session,
                    direction=ChatMessage.Direction.IN,
                    text=item.text or f"[{item.kind}]",
                    provider_message_id=item.message_id,
                )
                send_replies(session, greeting.replies)
                handled += 1
                continue
            cv = None
            if item.kind == "document":
                try:
                    cv = CvUpload(whatsapp.download_media(item.media_id, token), item.filename)
                except ValueError as exc:
                    turn = bot.handle_message(
                        session, item.text, provider_message_id=item.message_id
                    )
                    send_replies(session, [*turn.replies, str(exc)])
                    handled += 1
                    continue
            turn = bot.handle_message(
                session, item.text, cv=cv, provider_message_id=item.message_id
            )
            send_replies(session, turn.replies)
            handled += 1
    event.processed = True
    event.save(update_fields=["processed", "updated_at"])
    return handled
