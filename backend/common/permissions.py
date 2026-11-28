"""Permission classes. Role rules live in the role_permissions table, never in code (rule 2).

Views declare:
    module = "jobs"                          # permission module
    action_permissions = {"approve": "approve"}   # viewset action -> permission action (optional)
    permission_action = "read"               # APIView: fixed action (optional)

HasModulePermission resolves the caller's scopes for (module, action) and stores them on
`request.permission_scopes` (e.g. {"own"}); BaseCompanyViewSet narrows the queryset with them.
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

METHOD_ACTIONS = {
    "GET": "read",
    "HEAD": "read",
    "OPTIONS": "read",
    "POST": "create",
    "PUT": "update",
    "PATCH": "update",
    "DELETE": "delete",
}
VIEWSET_ACTIONS = {
    "list": "read",
    "retrieve": "read",
    "create": "create",
    "update": "update",
    "partial_update": "update",
    "destroy": "delete",
}


class _UserTypePermission(BasePermission):
    user_type = ""
    message = "This area is not available for your account type."
    code = "wrong_portal"

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user and user.is_authenticated and getattr(user, "user_type", "") == self.user_type
        )


class IsStaffUser(_UserTypePermission):
    user_type = "staff"


class IsClientUser(_UserTypePermission):
    user_type = "client"


class IsCandidateUser(_UserTypePermission):
    user_type = "candidate"


def resolve_action(request, view) -> str:
    explicit = getattr(view, "permission_action", None)
    if explicit:
        return explicit
    vs_action = getattr(view, "action", None)
    mapping = getattr(view, "action_permissions", {}) or {}
    if vs_action in mapping:
        return mapping[vs_action]
    if vs_action in VIEWSET_ACTIONS:
        return VIEWSET_ACTIONS[vs_action]
    return METHOD_ACTIONS.get(request.method, "read")


class HasModulePermission(BasePermission):
    message = "You do not have permission for this action."
    code = "permission_denied"

    def has_permission(self, request, view) -> bool:
        from apps.platform.services.permissions import get_scopes

        user = request.user
        if not (user and user.is_authenticated):
            return False
        module = getattr(view, "module", None)
        if not module:
            return False  # a view without a module is a programming error: deny
        action = resolve_action(request, view)
        scopes = get_scopes(user, module, action)
        if not scopes:
            return False
        request.permission_scopes = scopes
        request.permission_key = f"{module}.{action}"
        return True


class IsStaffOrClientUser(BasePermission):
    """For the few staff endpoints an agency client may also call (e.g. job approval)."""

    message = "This area is not available for your account type."
    code = "wrong_portal"

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user and user.is_authenticated and getattr(user, "user_type", "") in ("staff", "client")
        )
