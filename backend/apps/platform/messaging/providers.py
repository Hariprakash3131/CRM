"""Provider interface + implementations. Choose per channel with settings.MESSAGING_PROVIDERS,
e.g. {"email": "console", "sms": "console", "whatsapp": "console"} in dev."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)


class ProviderError(Exception):
    """Temporary failure: the task retries."""


@dataclass
class OutgoingMessage:
    channel: str
    to: str
    subject: str
    body: str
    provider_template_id: str = ""
    variables: dict = field(default_factory=dict)


@dataclass
class SendResult:
    provider: str
    provider_message_id: str = ""


class BaseProvider:
    name = "base"

    def send(self, message: OutgoingMessage) -> SendResult:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleProvider(BaseProvider):
    """Dev/test: logs the message and keeps it in `outbox` (tests read it)."""

    name = "console"
    outbox: list[OutgoingMessage] = []

    def send(self, message: OutgoingMessage) -> SendResult:
        ConsoleProvider.outbox.append(message)
        logger.info("[console %s] to=%s subject=%s", message.channel, message.to, message.subject)
        return SendResult(provider=self.name, provider_message_id=f"console-{len(self.outbox)}")


class SmtpEmailProvider(BaseProvider):
    """SMTP / Outlook via Django's email backend (EMAIL_HOST etc. in settings)."""

    name = "smtp"

    def send(self, message: OutgoingMessage) -> SendResult:
        try:
            EmailMessage(
                subject=message.subject,
                body=message.body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[message.to],
            ).send(fail_silently=False)
        except OSError as exc:  # network / SMTP errors
            raise ProviderError(str(exc)) from exc
        return SendResult(provider=self.name)


def _post_json(url: str, payload: dict, headers: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed https URLs
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:500]
        if exc.code >= 500 or exc.code == 429:
            raise ProviderError(f"HTTP {exc.code}: {body}") from exc
        raise ValueError(f"HTTP {exc.code}: {body}") from exc  # permanent: do not retry
    except urllib.error.URLError as exc:
        raise ProviderError(str(exc)) from exc


class Msg91SmsProvider(BaseProvider):
    """MSG91 Flow API: needs an approved DLT template (provider_template_id = flow id)."""

    name = "msg91"
    url = "https://control.msg91.com/api/v5/flow"

    def send(self, message: OutgoingMessage) -> SendResult:
        if not message.provider_template_id:
            raise ValueError("MSG91 needs provider_template_id (flow id) on the template")
        data = _post_json(
            self.url,
            {
                "template_id": message.provider_template_id,
                "recipients": [{"mobiles": message.to.lstrip("+"), **message.variables}],
            },
            {"authkey": settings.MSG91_AUTH_KEY},
        )
        return SendResult(provider=self.name, provider_message_id=str(data.get("message", "")))


class WhatsAppCloudProvider(BaseProvider):
    """WhatsApp Business Cloud API. Outside the 24-hour window only approved templates work."""

    name = "whatsapp_cloud"

    def send(self, message: OutgoingMessage) -> SendResult:
        url = (
            f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
            f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        )
        to = message.to.lstrip("+")
        if message.provider_template_id:
            payload = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "template",
                "template": {
                    "name": message.provider_template_id,
                    "language": {"code": message.variables.get("_language", "en")},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [
                                {"type": "text", "text": str(v)}
                                for k, v in message.variables.items()
                                if not k.startswith("_")
                            ],
                        }
                    ],
                },
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": message.body},
            }
        data = _post_json(
            url, payload, {"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}
        )
        msg_id = (data.get("messages") or [{}])[0].get("id", "")
        return SendResult(provider=self.name, provider_message_id=msg_id)


PROVIDERS: dict[str, type[BaseProvider]] = {
    "console": ConsoleProvider,
    "smtp": SmtpEmailProvider,
    "msg91": Msg91SmsProvider,
    "whatsapp_cloud": WhatsAppCloudProvider,
}


def get_provider(channel: str) -> BaseProvider:
    name = settings.MESSAGING_PROVIDERS.get(channel, "console")
    return PROVIDERS[name]()
