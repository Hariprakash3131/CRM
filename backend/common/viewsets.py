"""Base viewset: company filter + permission scope + audit hooks (CLAUDE.md rules 1, 2, 7)."""

from __future__ import annotations

from django.db.models import Q, QuerySet
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .permissions import HasModulePermission, IsStaffUser


class CompanyScopedMixin:
    """Filters by request.company and by the scopes HasModulePermission resolved.

    Per viewset, say which field means what for scoped roles:
        scope_owner_field = "owner"        # scope "own"
        scope_team_field = "team"          # scope "team" (compared with user.team_id)
        def assigned_q(self, user) -> Q    # scope "assigned"
    A scope with no mapping gives no rows (safe default).
    """

    scope_owner_field: str | None = None
    scope_team_field: str | None = None

    def assigned_q(self, user) -> Q | None:
        return None

    def get_company(self):
        return self.request.company

    def get_queryset(self) -> QuerySet:
        if getattr(self, "swagger_fake_view", False):  # schema generation, no request user
            return super().get_queryset().none()
        qs = super().get_queryset().filter(company_id=self.get_company().pk)
        return self.filter_by_scope(qs)

    def filter_by_scope(self, qs: QuerySet) -> QuerySet:
        scopes = getattr(self.request, "permission_scopes", None)
        if scopes is None or "all" in scopes:
            return qs
        user = self.request.user
        condition = Q(pk__in=[])
        if "own" in scopes and self.scope_owner_field:
            condition |= Q(**{self.scope_owner_field: user.pk})
        if "team" in scopes and self.scope_team_field and user.team_id:
            condition |= Q(**{self.scope_team_field: user.team_id})
        if "assigned" in scopes:
            assigned = self.assigned_q(user)
            if assigned is not None:
                condition |= assigned
        return qs.filter(condition)

    def perform_create(self, serializer):
        serializer.save(company=self.get_company())


class BaseCompanyViewSet(CompanyScopedMixin, viewsets.ModelViewSet):
    """Staff API base: JWT + staff token + module permission + company filter."""

    permission_classes = [IsAuthenticated, IsStaffUser, HasModulePermission]
    module: str = ""
    action_permissions: dict[str, str] = {}


class BaseCompanyReadOnlyViewSet(CompanyScopedMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsStaffUser, HasModulePermission]
    module: str = ""
    action_permissions: dict[str, str] = {}
