"""Messaging service used by every module (brief §7: every backend uses this message service).

    from apps.platform.messaging import send_email, send_sms, send_whatsapp
    send_email(company, to="a@b.test", template_code="shortlisted", context={...})

Each call writes a message_logs row (status queued) and enqueues a Celery task that delivers it
through the configured provider (console in dev/tests; SMTP, MSG91, WhatsApp Cloud in prod).
"""

from .service import send_email, send_message, send_sms, send_whatsapp

__all__ = ["send_email", "send_message", "send_sms", "send_whatsapp"]
