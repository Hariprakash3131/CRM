"""Deterministic look-up hashes for encrypted values (email_hash, phone_hash) and OTP codes."""

from __future__ import annotations

import hashlib
import hmac
import re

from django.conf import settings


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def normalize_phone(phone: str, default_country: str = "+91") -> str:
    """Return E.164. Indian 10-digit numbers get +91 (brief: mobile numbers stored with +91)."""
    raw = (phone or "").strip()
    if not raw:
        return ""
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        return "+" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        return default_country + digits
    raise ValueError("Enter a valid mobile number")


def hmac_hash(value: str, *, purpose: str = "lookup") -> str:
    """HMAC-SHA256 hex digest. `purpose` separates hash spaces (email vs otp, ...)."""
    key = f"{settings.FIELD_HASH_KEY}:{purpose}".encode()
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


def email_hash(email: str) -> str:
    return hmac_hash(normalize_email(email), purpose="email")


def phone_hash(phone: str) -> str:
    return hmac_hash(normalize_phone(phone), purpose="phone")


def mask_email(email: str) -> str:
    email = normalize_email(email)
    if "@" not in email:
        return "***"
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


def mask_phone(phone: str) -> str:
    phone = (phone or "").strip()
    return f"{phone[:3]}******{phone[-2:]}" if len(phone) >= 6 else "***"
