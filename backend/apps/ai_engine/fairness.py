"""Fairness filter (CLAUDE.md rule 3, brief §6.5): applied to every input before a prompt is built.

Always removed: gender, religion, caste, age / date of birth, photo, marital status, and contact
details (email, phone, address — the AI never needs them).
Blind mode also removes: candidate name and college / institution names.
"""

from __future__ import annotations

import re
from typing import Any

PROTECTED_KEYS = {
    "gender",
    "sex",
    "religion",
    "caste",
    "subcaste",
    "community",
    "age",
    "date_of_birth",
    "dob",
    "birth_date",
    "birthday",
    "photo",
    "photo_path",
    "photo_url",
    "picture",
    "image",
    "marital_status",
    "married",
    "nationality",
    # contact details: not protected attributes, but never needed by the AI (data minimisation)
    "email",
    "phone",
    "mobile",
    "address",
    "contact_email",
    "contact_phone",
}
PROTECTED_TOKENS = {"gender", "religion", "caste", "age", "dob", "birth", "photo", "marital"}
BLIND_KEYS = {
    "name",
    "full_name",
    "first_name",
    "last_name",
    "candidate_name",
    "college",
    "institution",
    "university",
    "school",
}

_LABELS = (
    r"gender|sex|religion|caste|sub-?caste|community|marital\s+status|date\s+of\s+birth|"
    r"d\.?\s?o\.?\s?b\.?|age|photo(?:graph)?|nationality|father'?s\s+name|husband'?s\s+name"
)
_LINE = re.compile(rf"^\s*(?:{_LABELS})\s*[:\-–]", re.IGNORECASE)
_INLINE = re.compile(rf"\b(?:{_LABELS})\s*[:\-–]\s*[^|,;\n]*", re.IGNORECASE)
_AGE_WORDS = re.compile(
    r"\b\d{2}\s*(?:years|yrs)\s*old\b|\bborn\s+(?:on|in)\b[^,.;\n]*", re.IGNORECASE
)
_MARITAL = re.compile(
    r"\b(?:married|unmarried|divorced|widowed|spinster|bachelor\s+status)\b", re.IGNORECASE
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w])(?:\+?\d[\d\s-]{8,14}\d)(?![\w])")
_INSTITUTION = re.compile(
    r"(?:[A-Z][\w&.'-]*\s+){0,6}"
    r"(?:College|University|Institute|School|Academy|Vidyalaya|Polytechnic)"
    r"(?:\s+of(?:\s+[A-Z][\w&'-]*){1,4})?(?:\s*\(fictional\))?"
)
_BLANKS = re.compile(r"\n{3,}")


def _key_is_protected(key: str, blind: bool) -> bool:
    k = key.lower()
    if k in PROTECTED_KEYS or set(k.split("_")) & PROTECTED_TOKENS:
        return True
    return blind and k in BLIND_KEYS


def clean_text(text: str, *, blind: bool = False, names: tuple[str, ...] | list[str] = ()) -> str:
    """Remove protected facts from free text (CV text, answers, chat messages)."""
    if not text:
        return ""
    lines = [line for line in text.splitlines() if not _LINE.match(line)]
    out = "\n".join(lines)
    out = _INLINE.sub("", out)
    out = _AGE_WORDS.sub("", out)
    out = _MARITAL.sub("", out)
    out = _EMAIL.sub("[email]", out)
    # Only real phone numbers (10+ digits); keeps date ranges such as "2019 - 2024".
    out = _PHONE.sub(
        lambda m: "[phone]" if sum(c.isdigit() for c in m.group()) >= 10 else m.group(), out
    )
    if blind:
        for name in names:
            for part in sorted({name, *name.split()}, key=len, reverse=True):
                if len(part) >= 3:
                    out = re.sub(rf"\b{re.escape(part)}\b", "[candidate]", out, flags=re.I)
        out = _INSTITUTION.sub("[institution]", out)
    out = re.sub(r"[ \t]*\|[ \t]*(?=\||$)", "", out, flags=re.M)  # tidy empty "a | | b" pieces
    return _BLANKS.sub("\n\n", out).strip()


def clean_value(value: Any, *, blind: bool = False, names=()) -> Any:
    if isinstance(value, dict):
        return {
            k: clean_value(v, blind=blind, names=names)
            for k, v in value.items()
            if not _key_is_protected(str(k), blind)
        }
    if isinstance(value, (list, tuple)):
        return [clean_value(v, blind=blind, names=names) for v in value]
    if isinstance(value, str):
        return clean_text(value, blind=blind, names=names)
    return value


def clean_dict(data: dict | None, *, blind: bool = False, names=()) -> dict:
    return clean_value(data or {}, blind=blind, names=names)
