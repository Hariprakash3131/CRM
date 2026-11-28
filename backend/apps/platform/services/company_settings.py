from __future__ import annotations

from typing import Any

from apps.platform.models import CompanySetting
from apps.platform.seed_data import DEFAULT_SETTINGS


def get_settings(company) -> dict[str, Any]:
    """Defaults from brief §6 merged with this company's saved values."""
    saved = dict(CompanySetting.objects.for_company(company).values_list("key", "value"))
    return {**DEFAULT_SETTINGS, **{k: v for k, v in saved.items() if k in DEFAULT_SETTINGS}}


def get_setting(company, key: str) -> Any:
    if key not in DEFAULT_SETTINGS:
        raise KeyError(key)
    row = CompanySetting.objects.for_company(company).filter(key=key).first()
    return row.value if row else DEFAULT_SETTINGS[key]


def update_settings(company, values: dict[str, Any], user) -> dict[str, Any]:
    """Returns {key: [old, new]} for the changed keys (for the audit log)."""
    current = get_settings(company)
    changes: dict[str, Any] = {}
    for key, value in values.items():
        if current.get(key) == value:
            continue
        CompanySetting.objects.update_or_create(
            company=company, key=key, defaults={"value": value, "updated_by": user}
        )
        changes[key] = [current.get(key), value]
    return changes
