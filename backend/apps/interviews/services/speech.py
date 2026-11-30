"""Azure Speech (STT/TTS in the browser): the server hands out a 10-minute token so the key
never reaches the browser."""

from __future__ import annotations

import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache

TOKEN_TTL = 9 * 60  # Azure tokens live 10 minutes


class SpeechUnavailable(Exception):
    pass


def token() -> dict:
    region, key = settings.AZURE_SPEECH_REGION, settings.AZURE_SPEECH_KEY
    if not (region and key):
        raise SpeechUnavailable("Azure Speech is not configured")
    cache_key = f"speech-token:{region}"
    cached = cache.get(cache_key)
    if cached:
        return {"token": cached, "region": region, "expires_in": TOKEN_TTL}
    req = urllib.request.Request(
        f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken",
        data=b"",
        headers={"Ocp-Apim-Subscription-Key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 - Azure endpoint
            value = resp.read().decode()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SpeechUnavailable(f"Azure Speech unreachable: {exc}") from exc
    cache.set(cache_key, value, TOKEN_TTL)
    return {"token": value, "region": region, "expires_in": TOKEN_TTL}
