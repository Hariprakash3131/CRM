"""File storage. DB rows keep only the path (CLAUDE.md: files go to Azure Blob; DB stores the path).

Dev/test: files live under settings.LOCAL_BLOB_ROOT. The Azure Blob backend (SAS upload URLs) is
added with the first upload endpoint (P4/P5) behind the same two functions.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings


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
