"""Scanned CVs → text with Azure Document Intelligence (prebuilt-read model, REST).

Not an Azure OpenAI call (rule 3 is about the language model); the CV image goes to Document
Intelligence only to read its text. Standard library HTTP, like the AI engine.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from django.conf import settings


class OCRUnavailable(Exception):
    """Document Intelligence is not configured (dev) — the CV waits for a recruiter."""


class OCRFailed(Exception):
    pass


def is_configured() -> bool:
    return bool(settings.AZURE_DOC_INTELLIGENCE_ENDPOINT and settings.AZURE_DOC_INTELLIGENCE_KEY)


def _request(url: str, *, data: bytes | None = None, content_type: str = ""):
    headers = {"Ocp-Apim-Subscription-Key": settings.AZURE_DOC_INTELLIGENCE_KEY}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        return urllib.request.urlopen(req, timeout=settings.OCR_TIMEOUT_S)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise OCRFailed(f"Document Intelligence unreachable: {exc}") from exc


def read_text(content: bytes, *, poll_every: float = 1.5, max_polls: int = 40) -> str:
    if not is_configured():
        raise OCRUnavailable("Azure Document Intelligence is not configured")
    url = (
        f"{settings.AZURE_DOC_INTELLIGENCE_ENDPOINT}/documentintelligence/documentModels/"
        f"prebuilt-read:analyze?api-version={settings.AZURE_DOC_INTELLIGENCE_API_VERSION}"
    )
    with _request(url, data=content, content_type="application/octet-stream") as resp:
        operation = resp.headers.get("Operation-Location")
    if not operation:
        raise OCRFailed("Document Intelligence did not return an operation URL")
    for _ in range(max_polls):
        with _request(operation) as resp:
            body = json.loads(resp.read() or b"{}")
        state = body.get("status")
        if state == "succeeded":
            return (body.get("analyzeResult") or {}).get("content", "")
        if state == "failed":
            raise OCRFailed(f"Document Intelligence failed: {body.get('error')}")
        time.sleep(poll_every)
    raise OCRFailed("Document Intelligence timed out")
