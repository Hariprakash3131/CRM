"""WhatsApp Business Cloud API: webhook signature, inbound parsing, media download, routing.

Meta signs every webhook POST with the app secret: header X-Hub-Signature-256 =
"sha256=" + HMAC-SHA256(app_secret, raw body). Unsigned or wrongly signed posts are refused.
Which company a message belongs to comes from the receiving number (phone_number_id): each
company's Integration(kind=whatsapp).config may set {"phone_number_id", "access_token"};
otherwise the platform number in settings belongs to WHATSAPP_DEFAULT_COMPANY.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings

from apps.platform.models import Company, Integration, IntegrationKind

GRAPH = "https://graph.facebook.com"
MAX_MEDIA_BYTES = 5 * 1024 * 1024


def signature_ok(raw_body: bytes, header: str) -> bool:
    secret = settings.WHATSAPP_APP_SECRET
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


@dataclass
class Inbound:
    phone_number_id: str
    wa_id: str
    profile_name: str
    message_id: str
    kind: str  # text | document | other
    text: str = ""
    media_id: str = ""
    filename: str = ""
    mime: str = ""


def parse_payload(payload: dict) -> list[Inbound]:
    out: list[Inbound] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            pnid = str((value.get("metadata") or {}).get("phone_number_id", ""))
            names = {
                c.get("wa_id"): ((c.get("profile") or {}).get("name") or "")
                for c in value.get("contacts") or []
            }
            for m in value.get("messages") or []:
                kind = m.get("type")
                item = Inbound(
                    phone_number_id=pnid,
                    wa_id=str(m.get("from", "")),
                    profile_name=names.get(m.get("from"), ""),
                    message_id=str(m.get("id", "")),
                    kind=kind if kind in ("text", "document") else "other",
                )
                if kind == "text":
                    item.text = (m.get("text") or {}).get("body", "")
                elif kind == "document":
                    doc = m.get("document") or {}
                    item.media_id = str(doc.get("id", ""))
                    item.filename = doc.get("filename") or "cv"
                    item.mime = doc.get("mime_type", "")
                    item.text = doc.get("caption", "")
                elif kind == "interactive":
                    reply = (m.get("interactive") or {}).get("button_reply") or {}
                    item.kind, item.text = "text", reply.get("title", "")
                out.append(item)
    return out


def phone_number_ids(payload: dict) -> set[str]:
    return {
        str(((c.get("value") or {}).get("metadata") or {}).get("phone_number_id", ""))
        for e in payload.get("entry") or []
        for c in e.get("changes") or []
    } - {""}


def company_for(phone_number_id: str) -> tuple[Company | None, str]:
    """(company, access_token) for the number that received the message."""
    for integ in Integration.objects.filter(
        kind=IntegrationKind.WHATSAPP, is_enabled=True
    ).select_related("company"):
        cfg = integ.config or {}
        if str(cfg.get("phone_number_id", "")) == phone_number_id and integ.company.is_active:
            return integ.company, cfg.get("access_token") or settings.WHATSAPP_ACCESS_TOKEN
    if phone_number_id and phone_number_id == settings.WHATSAPP_PHONE_NUMBER_ID:
        company = Company.objects.filter(
            slug=settings.WHATSAPP_DEFAULT_COMPANY, is_active=True
        ).first()
        return company, settings.WHATSAPP_ACCESS_TOKEN
    return None, ""


def _get(url: str, token: str) -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - Meta Graph URLs
        data = resp.read(MAX_MEDIA_BYTES + 1)
    if len(data) > MAX_MEDIA_BYTES:
        raise ValueError("The file is larger than 5 MB.")
    return data


def download_media(media_id: str, token: str) -> bytes:
    """Two steps: media id -> short-lived URL -> bytes (both need the access token)."""
    try:
        meta = json.loads(_get(f"{GRAPH}/{settings.WHATSAPP_API_VERSION}/{media_id}", token))
        return _get(meta["url"], token)
    except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not download the file from WhatsApp ({exc}).") from exc
