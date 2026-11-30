"""File storage. DB rows keep only the path (CLAUDE.md: files go to Azure Blob; DB stores the path).

Dev/test: files live under settings.LOCAL_BLOB_ROOT. The Azure Blob backend (SAS upload URLs) is
behind `upload_url` / `download_url` below (short-lived SAS; signed local URLs in dev).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, urlencode

from django.conf import settings
from django.core import signing
from django.utils import timezone


def _local_path(path: str) -> Path:
    root = Path(settings.LOCAL_BLOB_ROOT).resolve()
    full = (root / path).resolve()
    if root not in full.parents:
        raise ValueError("Path escapes the storage root")
    return full


def put_file(path: str, content: bytes) -> str:
    full = _local_path(path)
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(content)
    return path


def read_file(path: str) -> bytes:
    return _local_path(path).read_bytes()


def file_exists(path: str) -> bool:
    return _local_path(path).exists()


# ---------------------------------------------------------------- short-lived URLs (SAS)
# Browser -> storage uploads (CLAUDE.md: files go browser -> Azure Blob via short-lived SAS URL).
# With AZURE_STORAGE_ACCOUNT / _KEY / _CONTAINER set, these are Azure Blob service SAS URLs;
# otherwise (dev, tests) they point at our signed local endpoint /api/v1/files/local/<token>.


SAS_VERSION = "2022-11-02"
LOCAL_SALT = "storage.local-url"


def azure_configured() -> bool:
    return bool(
        settings.AZURE_STORAGE_ACCOUNT
        and settings.AZURE_STORAGE_KEY
        and settings.AZURE_STORAGE_CONTAINER
    )


def _azure_sas(path: str, permissions: str, minutes: int, content_type: str = "") -> str:
    account, container = settings.AZURE_STORAGE_ACCOUNT, settings.AZURE_STORAGE_CONTAINER
    expiry = (timezone.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
    resource = f"/blob/{account}/{container}/{path}"
    # Service SAS string-to-sign (version 2020-12-06 and later)
    string_to_sign = "\n".join(
        [
            permissions,
            "",
            expiry,
            resource,
            "",
            "",
            "https",
            SAS_VERSION,
            "b",
            "",
            "",
            "",
            "",
            "",
            "",
            content_type,
        ]
    )
    key = base64.b64decode(settings.AZURE_STORAGE_KEY)
    sig = base64.b64encode(hmac.new(key, string_to_sign.encode(), hashlib.sha256).digest())
    query = {
        "sv": SAS_VERSION,
        "sr": "b",
        "sp": permissions,
        "se": expiry,
        "spr": "https",
        "sig": sig.decode(),
    }
    if content_type:
        query["rsct"] = content_type
    return f"https://{account}.blob.core.windows.net/{container}/{quote(path)}?{urlencode(query)}"


def _local_url(path: str, op: str, minutes: int, content_type: str = "") -> str:
    token = signing.dumps({"p": path, "op": op, "ct": content_type, "m": minutes}, salt=LOCAL_SALT)
    return f"/api/v1/files/local/{token}/"


def upload_url(path: str, *, content_type: str, minutes: int = 10) -> dict:
    """{"url", "method", "headers", "path", "expires_in"} for a direct browser upload."""
    _local_path(path)  # refuses paths outside the storage root
    if azure_configured():
        return {
            "url": _azure_sas(path, "cw", minutes),
            "method": "PUT",
            "headers": {"x-ms-blob-type": "BlockBlob", "Content-Type": content_type},
            "path": path,
            "expires_in": minutes * 60,
        }
    return {
        "url": _local_url(path, "put", minutes, content_type),
        "method": "PUT",
        "headers": {"Content-Type": content_type},
        "path": path,
        "expires_in": minutes * 60,
    }


def download_url(path: str, *, minutes: int = 5) -> str:
    if azure_configured():
        return _azure_sas(path, "r", minutes)
    return _local_url(path, "get", minutes)


def check_local_token(token: str, op: str) -> dict:
    """Raises signing.BadSignature / SignatureExpired. Returns {"p", "ct"}."""
    data = signing.loads(token, salt=LOCAL_SALT, max_age=60 * 60)
    if data.get("op") != op:
        raise signing.BadSignature("wrong operation")
    # per-URL lifetime
    signing.loads(token, salt=LOCAL_SALT, max_age=int(data.get("m", 10)) * 60)
    return data


def delete_file(path: str) -> bool:
    """Delete a stored file (retention, data deletion). True if something was deleted."""
    if not path:
        return False
    if azure_configured():
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            _azure_sas(path, "d", 5), method="DELETE", headers={"x-ms-version": SAS_VERSION}
        )
        try:
            with urllib.request.urlopen(req, timeout=15):  # noqa: S310 - Azure Blob URL
                return True
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return False
            raise
    full = _local_path(path)
    if full.exists():
        full.unlink()
        return True
    return False
