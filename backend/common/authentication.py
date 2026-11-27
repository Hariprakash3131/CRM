"""JWT authentication that also fixes the caller's company (tenant) for the request.

- The token must carry the same company_id and user_type as the user row (no forged claims).
- request.company is set here and is the only source of tenant for every view.
- A platform admin (Super Admin / support) may act in another company with `X-Company-Id`;
  each such request is written to the audit log of the target company.
"""

from __future__ import annotations

from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication

COMPANY_HEADER = "HTTP_X_COMPANY_ID"


class CompanyJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result

        if token.get("company_id") != user.company_id or token.get("user_type") != user.user_type:
            raise exceptions.AuthenticationFailed(
                "Token does not match user.", code="token_invalid"
            )
        if not user.company.is_active:
            raise exceptions.AuthenticationFailed("Company is inactive.", code="company_inactive")

        company = user.company
        switch_to = request.META.get(COMPANY_HEADER)
        if switch_to and str(switch_to) != str(user.company_id):
            company = self._switch_company(request, user, switch_to)

        request._request.company = company
        return user, token

    @staticmethod
    def _switch_company(request, user, company_id: str):
        from apps.platform.models import Company
        from apps.platform.services.audit import log_event

        if not (user.user_type == "staff" and user.is_platform_admin):
            raise exceptions.PermissionDenied("You cannot act in another company.")
        try:
            company = Company.objects.get(pk=int(company_id), is_active=True)
        except (Company.DoesNotExist, ValueError):
            raise exceptions.NotFound("Company not found.") from None
        log_event(
            company=company,
            actor=user,
            action="platform.company_switch",
            reason=f"{request.method} {request.path}",
            request=request,
        )
        return company
