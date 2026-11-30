"""Dashboard API (build guide Step 12). Reads only the reporting views (metrics.py, as
crm_report). Scope from role_permissions: reports.read all → everything; own → the recruiter's
own applications; assigned → the client's own jobs (client portal)."""

from __future__ import annotations

from datetime import date

from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.services import export, metrics
from apps.hiring.services.clients import client_of
from apps.platform.services.audit import log_event
from apps.platform.services.permissions import get_scopes
from common.exceptions import APIError
from common.permissions import HasModulePermission, IsStaffOrClientUser

FILTER_PARAMS = [
    OpenApiParameter("date_from", OpenApiTypes.DATE, required=False),
    OpenApiParameter("date_to", OpenApiTypes.DATE, required=False),
    OpenApiParameter("job", int, required=False),
    OpenApiParameter("recruiter", int, required=False),
    OpenApiParameter("client", int, required=False),
    OpenApiParameter("source", int, required=False),
]


def _int(value, name):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise APIError("invalid_filter", f"{name} must be a number.") from exc


def _date(value, name):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise APIError("invalid_filter", f"{name} must be YYYY-MM-DD.") from exc


def filters_from(request, action: str = "read") -> metrics.Filters:
    p = request.query_params
    f = metrics.Filters(
        company_id=request.company.pk,
        date_from=_date(p.get("date_from"), "date_from"),
        date_to=_date(p.get("date_to"), "date_to"),
        job_id=_int(p.get("job"), "job"),
        recruiter_id=_int(p.get("recruiter"), "recruiter"),
        client_id=_int(p.get("client"), "client"),
        source_id=_int(p.get("source"), "source"),
    )
    if f.date_from and f.date_to and f.date_from > f.date_to:
        raise APIError("invalid_filter", "date_from must be before date_to.")
    scopes = get_scopes(request.user, "reports", action)
    if "all" not in scopes:
        if "assigned" in scopes and request.user.user_type == "client":
            client = client_of(request.user)
            f.forced = {"client_id": client.pk if client else -1}
        elif "own" in scopes:
            f.forced = {"recruiter_id": request.user.pk}
        else:
            f.forced = {"recruiter_id": -1}
    return f


class ReportsMixin:
    permission_classes = [IsAuthenticated, IsStaffOrClientUser, HasModulePermission]
    module = "reports"
    permission_action = "read"


@extend_schema(tags=["dashboard"])
class SummaryView(ReportsMixin, APIView):
    @extend_schema(
        summary="All dashboard KPIs (open jobs, funnel, rates, scores, offers, "
        "joinings, time-to-hire, cost-per-hire, top sources, integrity)",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        return Response(metrics.summary(filters_from(request)))


@extend_schema(tags=["dashboard"])
class FunnelView(ReportsMixin, APIView):
    @extend_schema(
        summary="Candidates who reached each stage", parameters=FILTER_PARAMS, responses={200: dict}
    )
    def get(self, request):
        return Response(metrics.funnel_reached(filters_from(request)))


@extend_schema(tags=["dashboard"])
class SourcesView(ReportsMixin, APIView):
    @extend_schema(summary="Source quality", parameters=FILTER_PARAMS, responses={200: dict})
    def get(self, request):
        return Response(metrics.sources(filters_from(request)))


@extend_schema(tags=["dashboard"])
class RecruitersView(ReportsMixin, APIView):
    @extend_schema(summary="Recruiter performance", parameters=FILTER_PARAMS, responses={200: dict})
    def get(self, request):
        return Response(metrics.recruiters(filters_from(request)))


@extend_schema(tags=["dashboard"])
class ForecastView(ReportsMixin, APIView):
    @extend_schema(
        summary="Time-to-fill forecast per open job (explained)",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        return Response(metrics.forecast(filters_from(request)))


@extend_schema(tags=["dashboard"])
class DropOffRiskView(ReportsMixin, APIView):
    @extend_schema(
        summary="Applications waiting too long in their stage (explained)",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        return Response(metrics.drop_off_risk(filters_from(request)))


class _CanExport(BasePermission):
    def has_permission(self, request, view) -> bool:
        return bool(get_scopes(request.user, "reports", "export"))


@extend_schema(tags=["dashboard"])
class ExportView(ReportsMixin, APIView):
    permission_classes = [IsAuthenticated, IsStaffOrClientUser, HasModulePermission, _CanExport]
    permission_action = "export"

    @extend_schema(
        summary="Excel or PDF of the dashboard (audit logged)",
        parameters=[*FILTER_PARAMS, OpenApiParameter("file", str, enum=["xlsx", "pdf"])],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request, name: str = "overview"):
        if name not in export.REPORTS:
            raise APIError("not_found", "Unknown report.", 404)
        fmt = request.query_params.get("file", "xlsx")  # not "format": DRF reserves it
        if fmt not in ("xlsx", "pdf"):
            raise APIError("invalid_format", "Use file=xlsx or file=pdf.")
        f = filters_from(request, "export")
        sheets = {k: v for k, v in export.tables(f).items() if k in export.REPORTS[name]}
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
        period = f"{f.date_from or 'start'} to {f.date_to or 'today'}"
        log_event(
            company=request.company,
            actor=request.user,
            action="report.export",
            changes={
                "format": fmt,
                "filters": {k: str(v) for k, v in vars(f).items() if v and k != "company_id"},
            },
            object_type="dashboard",
            request=request,
        )  # rule 7: exports are audited
        if fmt == "xlsx":
            body = export.xlsx(sheets)
            ctype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            body = export.pdf(
                sheets,
                company=request.company.name,
                period=period,
                generated=timezone.localtime().strftime("%d %b %Y %H:%M"),
            )
            ctype = "application/pdf"
        resp = HttpResponse(body, content_type=ctype)
        resp["Content-Disposition"] = f'attachment; filename="{name}-{stamp}.{fmt}"'
        return resp


@extend_schema(tags=["dashboard"])
class TimeToHireView(ReportsMixin, APIView):
    @extend_schema(
        summary="Time to hire (days, application to joining)",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        return Response(metrics.time_to_hire(filters_from(request)))


@extend_schema(tags=["dashboard"])
class CostPerHireView(ReportsMixin, APIView):
    @extend_schema(
        summary="Cost per hire (period) and per job",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        f = filters_from(request)
        hires = metrics.time_to_hire(f)["hires"]
        return Response({**metrics.cost_per_hire(f, hires), "jobs": metrics.cost_per_job(f)})


@extend_schema(tags=["dashboard"])
class IntegrityView(ReportsMixin, APIView):
    @extend_schema(
        summary="Proctoring reviews waiting (ids only)",
        parameters=FILTER_PARAMS,
        responses={200: dict},
    )
    def get(self, request):
        return Response(metrics.integrity(filters_from(request)))
