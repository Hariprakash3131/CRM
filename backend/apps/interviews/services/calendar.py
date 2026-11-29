"""Calendar sync: one event per scheduled interview in the company's recruiting calendar, with
the candidate (and interviewer) as attendees, so Outlook / Google send the invitation and the
Teams / Meet link comes back for human interviews.

Configuration per company in integrations (secrets encrypted):
  kind=outlook: {"tenant_id", "client_id", "client_secret", "organizer": "hiring@company"}
  kind=google:  {"service_account": {...json key...}, "calendar_id": "hiring@company"}
Fallback for the platform: settings MS_GRAPH_* / GOOGLE_CALENDAR_CREDENTIALS_JSON.
No configuration -> nothing to sync (dev). Only HTTP from the standard library; the Google
service-account JWT is signed with `cryptography` (approved library).
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache

from apps.platform.models import Integration, IntegrationKind

GRAPH = "https://graph.microsoft.com/v1.0"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_EVENTS = "https://www.googleapis.com/calendar/v3/calendars/{cal}/events"


class CalendarError(Exception):
    pass


@dataclass
class EventResult:
    event_id: str
    meeting_link: str = ""


def _http(
    method: str, url: str, *, headers: dict, body: dict | bytes | None = None, form: bool = False
) -> dict:
    data = None
    headers = dict(headers)
    if isinstance(body, dict):
        if form:
            data = urllib.parse.urlencode(body).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https hosts
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raise CalendarError(f"HTTP {exc.code}: {exc.read()[:300]!r}") from exc
    except urllib.error.URLError as exc:
        raise CalendarError(str(exc)) from exc


def _config(company) -> tuple[str, dict] | None:
    for kind in (IntegrationKind.OUTLOOK, IntegrationKind.GOOGLE):
        integ = Integration.objects.filter(company=company, kind=kind, is_enabled=True).first()
        if integ and integ.config:
            return kind, integ.config
    if settings.MS_GRAPH_TENANT_ID and settings.MS_GRAPH_CLIENT_ID:
        return IntegrationKind.OUTLOOK, {
            "tenant_id": settings.MS_GRAPH_TENANT_ID,
            "client_id": settings.MS_GRAPH_CLIENT_ID,
            "client_secret": settings.MS_GRAPH_CLIENT_SECRET,
            "organizer": settings.MS_GRAPH_ORGANIZER,
        }
    if settings.GOOGLE_CALENDAR_CREDENTIALS_JSON:
        return IntegrationKind.GOOGLE, {
            "service_account": json.loads(settings.GOOGLE_CALENDAR_CREDENTIALS_JSON),
            "calendar_id": settings.GOOGLE_CALENDAR_ID,
        }
    return None


# ------------------------------------------------------------------ Outlook (Microsoft Graph)


def _graph_token(cfg: dict) -> str:
    key = f"graph-token:{cfg['tenant_id']}:{cfg['client_id']}"
    token = cache.get(key)
    if token:
        return token
    data = _http(
        "POST",
        f"https://login.microsoftonline.com/{cfg['tenant_id']}/oauth2/v2.0/token",
        headers={},
        body={
            "grant_type": "client_credentials",
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "scope": "https://graph.microsoft.com/.default",
        },
        form=True,
    )
    cache.set(key, data["access_token"], max(60, int(data.get("expires_in", 3600)) - 120))
    return data["access_token"]


def _graph_event(event: dict, online: bool) -> dict:
    body = {
        "subject": event["title"],
        "body": {"contentType": "text", "content": event["description"]},
        "start": {"dateTime": event["start"].strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"},
        "end": {"dateTime": event["end"].strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"},
        "attendees": [
            {"emailAddress": {"address": a}, "type": "required"} for a in event["attendees"]
        ],
    }
    if online:
        body.update(isOnlineMeeting=True, onlineMeetingProvider="teamsForBusiness")
    return body


# ------------------------------------------------------------------ Google Calendar


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _google_token(cfg: dict) -> str:
    sa = cfg["service_account"]
    key = f"google-token:{sa['client_email']}:{cfg['calendar_id']}"
    token = cache.get(key)
    if token:
        return token
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "iss": sa["client_email"],
        "scope": "https://www.googleapis.com/auth/calendar.events",
        "aud": GOOGLE_TOKEN_URL,
        "iat": now,
        "exp": now + 3600,
        "sub": cfg["calendar_id"],  # domain-wide delegation: act as the recruiting mailbox
    }
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
    private_key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
    signature = private_key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    data = _http(
        "POST",
        GOOGLE_TOKEN_URL,
        headers={},
        body={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": f"{signing_input}.{_b64(signature)}",
        },
        form=True,
    )
    cache.set(key, data["access_token"], max(60, int(data.get("expires_in", 3600)) - 120))
    return data["access_token"]


def _google_event(event: dict, online: bool, request_id: str) -> dict:
    body = {
        "summary": event["title"],
        "description": event["description"],
        "start": {"dateTime": event["start"].isoformat()},
        "end": {"dateTime": event["end"].isoformat()},
        "attendees": [{"email": a} for a in event["attendees"]],
    }
    if online:
        body["conferenceData"] = {
            "createRequest": {
                "requestId": request_id,
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }
    return body


# ------------------------------------------------------------------ public


def event_for(interview) -> dict:
    app = interview.application
    start = interview.scheduled_at
    attendees = [app.candidate.email]
    if interview.interviewer_id:
        attendees.append(interview.interviewer.email)
    return {
        "title": f"{interview.get_round_display()}: {app.job.title} – {app.candidate.full_name}",
        "description": (
            f"{interview.get_round_display()} for {app.job.title}. "
            + ("Join from the candidate portal." if interview.kind == "ai" else "")
        ),
        "start": start,
        "end": start + timedelta(minutes=interview.duration_min),
        "attendees": attendees,
    }


def upsert_event(interview) -> EventResult | None:
    """Create or move the event. Returns None when no calendar is configured."""
    conf = _config(interview.application.job.company)
    if conf is None:
        return None
    kind, cfg = conf
    event = event_for(interview)
    online = interview.kind == "human"
    same = interview.calendar_provider == kind and interview.calendar_event_id
    if kind == IntegrationKind.OUTLOOK:
        headers = {"Authorization": f"Bearer {_graph_token(cfg)}"}
        base = f"{GRAPH}/users/{urllib.parse.quote(cfg['organizer'])}/events"
        if same:
            data = _http(
                "PATCH",
                f"{base}/{interview.calendar_event_id}",
                headers=headers,
                body=_graph_event(event, online),
            )
        else:
            data = _http("POST", base, headers=headers, body=_graph_event(event, online))
        link = ((data.get("onlineMeeting") or {}).get("joinUrl")) or ""
        return EventResult(data.get("id", interview.calendar_event_id), link)
    headers = {"Authorization": f"Bearer {_google_token(cfg)}"}
    base = GOOGLE_EVENTS.format(cal=urllib.parse.quote(cfg["calendar_id"]))
    query = "?conferenceDataVersion=1&sendUpdates=all"
    body = _google_event(
        event, online, f"crm-interview-{interview.pk}-{interview.reschedule_count}"
    )
    if same:
        data = _http(
            "PATCH", f"{base}/{interview.calendar_event_id}{query}", headers=headers, body=body
        )
    else:
        data = _http("POST", f"{base}{query}", headers=headers, body=body)
    return EventResult(data.get("id", ""), data.get("hangoutLink", ""))


def delete_event(interview) -> None:
    conf = _config(interview.application.job.company)
    if conf is None or not interview.calendar_event_id:
        return
    kind, cfg = conf
    if kind == IntegrationKind.OUTLOOK:
        _http(
            "DELETE",
            f"{GRAPH}/users/{urllib.parse.quote(cfg['organizer'])}/events/"
            f"{interview.calendar_event_id}",
            headers={"Authorization": f"Bearer {_graph_token(cfg)}"},
        )
    else:
        _http(
            "DELETE",
            GOOGLE_EVENTS.format(cal=urllib.parse.quote(cfg["calendar_id"]))
            + f"/{interview.calendar_event_id}?sendUpdates=all",
            headers={"Authorization": f"Bearer {_google_token(cfg)}"},
        )
