from __future__ import annotations

from typing import Any

from apps.platform.models import AuditLog


def client_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (
        (forwarded.split(",")[0].strip() or None) if forwarded else request.META.get("REMOTE_ADDR")
    )


def log_event(
    *,
    company,
    actor=None,
    action: str,
    obj: Any = None,
    reason: str = "",
    changes: dict | None = None,
    request=None,
    object_type: str = "",
    object_id: str | int = "",
) -> AuditLog:
    """Append one audit row. Use for views of recordings/clips, overrides, decisions, exports,
    deletions, role changes and cross-company access (CLAUDE.md rule 7)."""
    if obj is not None:
        object_type = object_type or obj._meta.model_name
        object_id = object_id or obj.pk
    actor = actor if getattr(actor, "is_authenticated", False) else None
    return AuditLog.objects.create(
        company_id=getattr(company, "pk", company),
        actor=actor,
        actor_type=getattr(actor, "user_type", "system") if actor else "system",
        action=action,
        object_type=object_type,
        object_id=str(object_id or ""),
        reason=reason or "",
        changes=changes or {},
        ip=client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request else ""),
    )
