"""M2 staff API (build guide Part D · M2). Public career-page endpoints are in public_views.py."""

from __future__ import annotations

import secrets

from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.jobs import serializers as s
from apps.jobs.models import Application, BulkUpload, HiringCost, Job, JobFeed, Source
from apps.jobs.services import jobs as job_service
from apps.jobs.services.applications import ApplicationError, CvUpload
from apps.jobs.services.intake import start_bulk_upload
from apps.platform.services.permissions import get_scopes
from common.audit import AuditMixin
from common.exceptions import APIError
from common.permissions import HasModulePermission, IsStaffOrClientUser, IsStaffUser
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet

STAFF = [IsAuthenticated, IsStaffUser, HasModulePermission]
STAFF_OR_CLIENT = [IsAuthenticated, IsStaffOrClientUser, HasModulePermission]
CLIENT_ACTIONS = {"list", "retrieve", "approve", "reject"}


def state_error(exc: job_service.JobStateError) -> APIError:
    conflict = exc.code in ("invalid_transition", "not_pending")
    return APIError(exc.code, str(exc), 409 if conflict else 400)


def visible_jobs(request, action: str = "read"):
    """Jobs the caller may see for `jobs.<action>` (same scope rules as JobViewSet)."""
    user = request.user
    scopes = get_scopes(user, "jobs", action)
    qs = Job.objects.filter(company_id=request.company.pk)
    if "all" in scopes:
        return qs
    cond = Q(pk__in=[])
    if "own" in scopes:
        cond |= Q(owner=user)
    if "team" in scopes and user.team_id:
        cond |= Q(team_id=user.team_id)
    if "assigned" in scopes:
        cond |= Q(client__client_users__user=user)
    return qs.filter(cond)


@extend_schema(
    tags=["jobs"],
    parameters=[
        OpenApiParameter("status", str, required=False),
        OpenApiParameter("client", int, required=False),
        OpenApiParameter("owner", int, required=False),
        OpenApiParameter("search", str, required=False, description="Title"),
    ],
)
class JobViewSet(AuditMixin, BaseCompanyViewSet):
    """Jobs. Status changes only through the action endpoints (state machine on the server)."""

    serializer_class = s.JobSerializer
    module = "jobs"
    scope_owner_field = "owner"
    scope_team_field = "team"
    audit_object_type = "job"
    search_fields = ["title"]
    ordering_fields = ["created_at", "published_at", "title"]
    ordering = ["-created_at", "-id"]  # Meta.ordering is dropped on annotated (COUNT) queries

    queryset = (
        Job.objects.select_related("company", "owner")
        .prefetch_related("rounds")
        .annotate(application_count=Count("applications", distinct=True))
    )

    @property
    def action_permissions(self):
        rounds = "update" if self.request.method == "PUT" else "read"
        return {
            "submit": "update",
            "approve": "approve",
            "reject": "approve",
            "hold": "update",
            "reopen": "update",
            "close": "update",
            "rounds": rounds,
        }

    def get_permissions(self):
        classes = STAFF_OR_CLIENT if self.action in CLIENT_ACTIONS else STAFF
        return [c() for c in classes]

    def assigned_q(self, user):
        return Q(client__client_users__user=user)

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        for key in ("status", "client", "owner"):
            if p.get(key):
                qs = qs.filter(**{key: p[key]})
        return qs

    def perform_create(self, serializer):
        company = self.get_company()
        serializer.save(
            company=company,
            owner=self.request.user,
            slug=job_service.unique_slug(company, serializer.validated_data["title"]),
        )
        self._log("create", serializer.instance, {"title": serializer.instance.title})

    def perform_update(self, serializer):
        job = serializer.instance
        if job.status not in job_service.EDITABLE:
            raise APIError("job_locked", "This job cannot be edited in its current status.", 409)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.status != "draft" or instance.applications.exists():
            raise APIError(
                "job_locked", "Only draft jobs without applications can be deleted.", 409
            )
        super().perform_destroy(instance)

    def _transition(self, fn, request, serializer_class=None, **extra):
        job = self.get_object()
        data = {}
        if serializer_class:
            ser = serializer_class(data=request.data)
            ser.is_valid(raise_exception=True)
            data = ser.validated_data
        try:
            job = fn(job, actor=request.user, request=request, **extra, **data)
        except job_service.JobStateError as exc:
            raise state_error(exc) from exc
        job = self.get_queryset().get(pk=job.pk)
        return Response(s.JobSerializer(job, context=self.get_serializer_context()).data)

    @extend_schema(summary="Send a draft job for approval", request=None, responses=s.JobSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        job = self.get_object()
        problems = job_service.submission_problems(job)
        if problems:
            return Response(
                {
                    "code": "job_incomplete",
                    "message": "Complete the job before sending it for approval.",
                    "fields": problems,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return self._transition(job_service.submit, request)

    @extend_schema(
        summary="Approve and publish (HR Manager or the job's client)",
        request=s.ApproveSerializer,
        responses=s.JobSerializer,
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._transition(job_service.decide, request, s.ApproveSerializer, approve=True)

    @extend_schema(
        summary="Send back to draft with a comment",
        request=s.RejectSerializer,
        responses=s.JobSerializer,
    )
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._transition(job_service.decide, request, s.RejectSerializer, approve=False)

    @extend_schema(
        summary="Put an open job on hold", request=s.HoldSerializer, responses=s.JobSerializer
    )
    @action(detail=True, methods=["post"])
    def hold(self, request, pk=None):
        return self._transition(job_service.hold, request, s.HoldSerializer)

    @extend_schema(summary="Reopen a job on hold", request=None, responses=s.JobSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        return self._transition(job_service.reopen, request)

    @extend_schema(
        summary="Close as filled or cancelled", request=s.CloseSerializer, responses=s.JobSerializer
    )
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        return self._transition(job_service.close, request, s.CloseSerializer)

    @extend_schema(
        methods=["GET"], summary="Rounds and pass marks", responses=s.JobRoundsSerializer
    )
    @extend_schema(
        methods=["PUT"],
        summary="Replace the job's rounds",
        request=s.JobRoundsSerializer,
        responses=s.JobRoundsSerializer,
    )
    @action(detail=True, methods=["get", "put"])
    def rounds(self, request, pk=None):
        job = self.get_object()
        if request.method == "PUT":
            if job.status not in job_service.EDITABLE:
                raise APIError(
                    "job_locked", "This job cannot be edited in its current status.", 409
                )
            ser = s.JobRoundsSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            job_service.replace_rounds(job, ser.validated_data["rounds"])
            self._log("rounds_update", job, {"rounds": len(ser.validated_data["rounds"])})
        return Response(s.JobRoundsSerializer({"rounds": job.rounds.all()}).data)


@extend_schema(tags=["jobs"])
class SourceViewSet(AuditMixin, BaseCompanyViewSet):
    """Application sources. Everyone with jobs.read can list them; changes need settings rights."""

    queryset = Source.objects.all()
    serializer_class = s.SourceSerializer
    audit_object_type = "source"
    pagination_class = None

    @property
    def module(self):
        return "jobs" if self.request.method in ("GET", "HEAD", "OPTIONS") else "settings"

    @property
    def action_permissions(self):
        return {"list": "read", "retrieve": "read"}

    def filter_by_scope(self, qs):
        return qs  # company configuration: scope does not narrow it

    def perform_destroy(self, instance):
        if Application.objects.filter(source=instance).exists():
            raise APIError("source_in_use", "Deactivate a source that has applications.", 409)
        super().perform_destroy(instance)


@extend_schema(
    tags=["applications"],
    parameters=[
        OpenApiParameter("job", int, required=False),
        OpenApiParameter("status", str, required=False),
        OpenApiParameter("source", str, required=False, description="Source code"),
        OpenApiParameter("duplicate", bool, required=False),
    ],
)
class ApplicationViewSet(BaseCompanyReadOnlyViewSet):
    """Applications (status changes are M3 `/candidates/{id}/status`)."""

    queryset = Application.objects.select_related("job", "candidate", "source")
    serializer_class = s.ApplicationSerializer
    module = "candidates"
    scope_owner_field = "owner"
    scope_team_field = "team"
    action_permissions = {"bulk_upload": "create"}

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        if p.get("job"):
            qs = qs.filter(job_id=p["job"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("source"):
            qs = qs.filter(source__code=p["source"])
        if p.get("duplicate") in ("true", "1"):
            qs = qs.exclude(duplicate_match="")
        return qs

    @extend_schema(
        summary="Bulk CV upload (processed in the background; poll /bulk-uploads/{id})",
        request={"multipart/form-data": s.BulkUploadRequestSerializer},
        responses={202: s.BulkUploadSerializer},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk-upload",
        parser_classes=[MultiPartParser, FormParser],
    )
    def bulk_upload(self, request):
        ser = s.BulkUploadRequestSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        ser.is_valid(raise_exception=True)
        job = ser.validated_data["job"]
        if not visible_jobs(request).filter(pk=job.pk).exists():
            raise APIError("not_found", "Job not found.", 404)
        files = [CvUpload(f.read(), f.name) for f in ser.validated_data["files"]]
        try:
            upload = start_bulk_upload(
                job, files, actor=request.user, notify=ser.validated_data["notify_candidates"]
            )
        except ApplicationError as exc:
            raise APIError(exc.code, str(exc), 409) from exc
        upload = BulkUpload.objects.prefetch_related("items").get(pk=upload.pk)
        return Response(s.BulkUploadSerializer(upload).data, status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["applications"])
class BulkUploadViewSet(BaseCompanyReadOnlyViewSet):
    queryset = BulkUpload.objects.prefetch_related("items")
    serializer_class = s.BulkUploadSerializer
    module = "candidates"
    scope_owner_field = "uploaded_by"
    action_permissions = {"list": "create", "retrieve": "create"}


@extend_schema(tags=["jobs"])
class JobFeedViewSet(AuditMixin, BaseCompanyViewSet):
    """Portal feeds. The token in `feed_url` identifies the portal (for source counting)."""

    queryset = JobFeed.objects.select_related("company", "source")
    serializer_class = s.JobFeedSerializer
    module = "settings"
    audit_object_type = "job_feed"

    def perform_create(self, serializer):
        serializer.save(company=self.get_company(), token=secrets.token_urlsafe(32))
        self._log("create", serializer.instance, {"name": serializer.instance.name})


@extend_schema(
    tags=["jobs"],
    parameters=[OpenApiParameter("job", int, required=False)],
)
class HiringCostViewSet(AuditMixin, BaseCompanyViewSet):
    """Spend per job / source (₹) for cost-per-hire."""

    queryset = HiringCost.objects.order_by("-spent_on", "-id")
    serializer_class = s.HiringCostSerializer
    module = "jobs"
    scope_owner_field = "job__owner"
    scope_team_field = "job__team"
    audit_object_type = "hiring_cost"

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("job"):
            qs = qs.filter(job_id=self.request.query_params["job"])
        return qs

    def perform_create(self, serializer):
        job = serializer.validated_data.get("job")
        if job and not visible_jobs(self.request, "update").filter(pk=job.pk).exists():
            raise APIError("not_found", "Job not found.", 404)
        super().perform_create(serializer)
