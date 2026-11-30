"""Permission map from role_permissions, cached in Redis per (user, perm_version).

Changing a user's roles or a role's permissions bumps users.perm_version, so the next request
uses a new cache key and the change takes effect at once.
"""

from __future__ import annotations

from collections import defaultdict

from django.core.cache import cache
from django.db.models import F

from apps.platform.models import RolePermission, User, UserRole

CACHE_TTL = 15 * 60


def _cache_key(user: User) -> str:
    return f"perm:{user.pk}:{user.perm_version}"


def build_permission_map(user: User) -> dict[str, list[str]]:
    rows = RolePermission.objects.filter(
        company_id=user.company_id,
        role__user_roles__user_id=user.pk,
        role__user_type=user.user_type,  # a client token can never use a staff role
    ).values_list("permission__module", "permission__action", "scope")
    result: dict[str, set[str]] = defaultdict(set)
    for module, action, scope in rows:
        result[f"{module}.{action}"].add(scope)
    return {key: sorted(scopes) for key, scopes in result.items()}


def get_permission_map(user: User) -> dict[str, list[str]]:
    if not user.is_active:
        return {}
    key = _cache_key(user)
    perm_map = cache.get(key)
    if perm_map is None:
        perm_map = build_permission_map(user)
        cache.set(key, perm_map, CACHE_TTL)
    return perm_map


def get_scopes(user: User, module: str, action: str) -> set[str]:
    return set(get_permission_map(user).get(f"{module}.{action}", []))


def has_permission(user: User, module: str, action: str) -> bool:
    return bool(get_scopes(user, module, action))


def bump_users_with_role(role_id: int) -> int:
    """Call after a role's permissions change."""
    user_ids = UserRole.objects.filter(role_id=role_id).values_list("user_id", flat=True)
    return User.objects.filter(pk__in=list(user_ids)).update(perm_version=F("perm_version") + 1)


def users_with_permission(company_id: int, module: str, action: str, scope: str = "all"):
    """Active staff whose roles grant module.action with this scope (e.g. for notifications)."""

    role_ids = RolePermission.objects.filter(
        company_id=company_id, permission__module=module, permission__action=action, scope=scope
    ).values_list("role_id", flat=True)
    user_ids = UserRole.objects.filter(role_id__in=list(role_ids)).values_list("user_id", flat=True)
    return User.objects.filter(
        pk__in=list(user_ids), user_type="staff", is_active=True, is_platform_admin=False
    ).order_by("id")
