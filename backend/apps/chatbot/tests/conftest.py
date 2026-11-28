"""Chatbot fixtures (fictional people only)."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from apps.ai_engine.tests.conftest import capture_prompts  # noqa: F401
from apps.candidates.tests.conftest import SCREEN_JOB, screen_job, strong_cv  # noqa: F401
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401

APP_SECRET = "fictional-app-secret"
VERIFY = "fictional-verify-token"
PNID = "100200300"


@pytest.fixture
def wa_settings(settings, company_a):
    settings.WHATSAPP_APP_SECRET = APP_SECRET
    settings.WHATSAPP_VERIFY_TOKEN = VERIFY
    settings.WHATSAPP_PHONE_NUMBER_ID = PNID
    settings.WHATSAPP_DEFAULT_COMPANY = company_a.slug
    return settings


def wa_payload(
    wa_id: str,
    msg_id: str,
    *,
    text: str = "",
    document: dict | None = None,
    name: str = "Divya Sekar",
) -> dict:
    message = {"from": wa_id, "id": msg_id, "timestamp": "1764300000"}
    if document:
        message.update(type="document", document=document)
    else:
        message.update(type="text", text={"body": text})
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "910000000000",
                                "phone_number_id": PNID,
                            },
                            "contacts": [{"profile": {"name": name}, "wa_id": wa_id}],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }


def sign(body: bytes, secret: str = APP_SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def wa_post(api, django_capture_on_commit_callbacks):
    """wa_post(payload, signature=None) -> response; runs the Celery work eagerly."""

    def _post(payload: dict, signature: str | None = None):
        body = json.dumps(payload).encode()
        with django_capture_on_commit_callbacks(execute=True):
            return api().post(
                "/api/v1/webhooks/whatsapp/",
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature if signature is not None else sign(body),
            )

    return _post


class WebChat:
    def __init__(self, api, capture, client=None):
        self.api, self.capture, self.client = api, capture, client
        self.id = self.token = None

    def _c(self):
        return self.client or self.api()

    def start(self, company, job=None, *, consent=True, language="en"):
        body = {"company": company.slug, "language": language, "consent_data_use": consent}
        if job is not None:
            body["job"] = job.slug
        r = self._c().post("/api/v1/chat/sessions/", body, format="json")
        assert r.status_code == 201, r.data
        self.id, self.token = r.data["id"], r.data["token"]
        return r.data

    def say(self, text="", cv: bytes | None = None, name="cv.pdf"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        url = f"/api/v1/chat/sessions/{self.id}/messages/"
        with self.capture(execute=True):
            if cv is not None:
                f = SimpleUploadedFile(name, cv, content_type="application/pdf")
                r = self._c().post(
                    url, {"text": text, "cv": f}, format="multipart", HTTP_X_CHAT_TOKEN=self.token
                )
            else:
                r = self._c().post(url, {"text": text}, format="json", HTTP_X_CHAT_TOKEN=self.token)
        assert r.status_code == 200, r.data
        return r.data


@pytest.fixture
def web_chat(api, django_capture_on_commit_callbacks):
    return lambda client=None: WebChat(api, django_capture_on_commit_callbacks, client)
