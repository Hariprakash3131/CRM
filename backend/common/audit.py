"""AuditMixin: writes an audit_logs row for create/update/delete through a viewset (rule 7)."""

from __future__ import annotations

import json

from django.core.serializers.json import DjangoJSONEncoder
from django.forms.models import model_to_dict


def _snapshot(instance, exclude: set[str]) -> dict:
    data = model_to_dict(instance)
    clean = {k: v for k, v in data.items() if k not in exclude and not k.endswith("_hash")}
    return json.loads(json.dumps(clean, cls=DjangoJSONEncoder))  # Decimal, dates -> JSON-safe


class AuditMixin:
    audit_object_type: str = ""  # e.g. "role"; defaults to model name
    audit_exclude_fields: set[str] = {"password", "config", "email", "phone", "body"}

    def _object_type(self, instance) -> str:
        return self.audit_object_type or instance._meta.model_name

    def _log(self, action: str, instance, changes: dict | None = None, reason: str = "") -> None:
        from apps.platform.services.audit import log_event

        log_event(
            company=self.request.company,
            actor=self.request.user,
            action=f"{self._object_type(instance)}.{action}",
            obj=instance,
            changes=changes or {},
            reason=reason,
            request=self.request,
        )

    def perform_create(self, serializer):
        super().perform_create(serializer)
        self._log(
            "create", serializer.instance, _snapshot(serializer.instance, self.audit_exclude_fields)
        )

    def perform_update(self, serializer):
        before = _snapshot(serializer.instance, self.audit_exclude_fields)
        super().perform_update(serializer)
        after = _snapshot(serializer.instance, self.audit_exclude_fields)
        diff = {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}
        self._log("update", serializer.instance, diff)

    def perform_destroy(self, instance):
        self._log("delete", instance, _snapshot(instance, self.audit_exclude_fields))
        super().perform_destroy(instance)
