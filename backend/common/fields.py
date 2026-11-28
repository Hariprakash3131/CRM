"""Field-level encryption (CLAUDE.md rule 5) using `cryptography` Fernet (AES-128-CBC + HMAC).

Keys come from settings.FIELD_ENCRYPTION_KEYS (comma-separated Fernet keys; the first one
encrypts, all of them decrypt, so keys can be rotated). Encrypted values are not searchable:
store a hash column (common.hashing.hmac_hash) next to anything you need to look up.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

PREFIX = "enc:"


@lru_cache(maxsize=1)
def _fernet(keys: tuple[str, ...]) -> MultiFernet:
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS is empty")
    return MultiFernet([Fernet(k.encode()) for k in keys])


def get_fernet() -> MultiFernet:
    return _fernet(tuple(settings.FIELD_ENCRYPTION_KEYS))


def encrypt_str(value: str) -> str:
    return PREFIX + get_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_str(value: str) -> str:
    if not value.startswith(PREFIX):
        raise ValueError("Value is not encrypted (missing prefix)")
    try:
        return get_fernet().decrypt(value[len(PREFIX) :].encode("ascii")).decode("utf-8")
    except InvalidToken as exc:  # wrong key or tampered data
        raise ValueError("Cannot decrypt field value") from exc


class EncryptedTextField(models.TextField):
    """Stores `enc:<fernet token>` in the DB, gives plain text in Python. Not filterable."""

    def get_prep_value(self, value: Any) -> Any:
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return encrypt_str(str(value))

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return value
        return decrypt_str(value)

    def get_lookup(self, lookup_name):
        # Fernet tokens are random per write, so equality lookups can never match.
        # Filter on the matching *_hash column instead.
        if lookup_name != "isnull":
            raise TypeError(
                f"Encrypted fields do not support '{lookup_name}' lookups; use the hash column"
            )
        return super().get_lookup(lookup_name)


class EncryptedIntegerField(EncryptedTextField):
    """Integer stored encrypted (salary / CTC in rupees per year). Not sortable or summable in SQL:
    reporting views never expose individual salaries anyway (brief: crm_report)."""

    def get_prep_value(self, value: Any) -> Any:
        if value is None or value == "":
            return None
        return encrypt_str(str(int(value)))

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return None
        return int(decrypt_str(value))

    def to_python(self, value: Any) -> Any:
        if value is None or value == "":
            return None
        return int(value)


class EncryptedJSONField(EncryptedTextField):
    """JSON value encrypted as a whole (e.g. integration secrets, salary breakup)."""

    def get_prep_value(self, value: Any) -> Any:
        if value is None:
            return None
        return encrypt_str(json.dumps(value, separators=(",", ":"), sort_keys=True))

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return None
        return json.loads(decrypt_str(value))

    def to_python(self, value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value
