"""M3 staff API (build guide Part D · M3): candidates, timeline, screening, overrides, CV flags,
compare, talent pool. Screening itself runs in Celery; endpoints only read or queue it."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Prefetch, Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.candidates import serializers as s
from apps.candidates.models import (
    Candidate,
    CvFlag,
    ScreeningResult,
    TalentPoolEntry,
)
from apps.candidates.services import blind, screening
from apps.candidates.services.status import StatusChangeError, change_status
from apps.jobs.models import Application, Job
from apps.platform.services.audit import log_event
from common.audit import AuditMixin
from common.exceptions import APIError
from common.pagination import paged
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet

MAX_COMPARE = 4


def screening_error(exc: screening.ScreeningError) -> APIError:
    conflict = exc.code in ("not_overridable", "stale_result", "not_screenable", "no_change")
    return APIError(exc.code, str(exc), 409 if conflict else 400)


class HiddenIdsMixin:
    """Computes the blind-mode hidden set for the candidates being serialised."""

    def hidden_for(self, candidate_ids, job=None) -> set[int]:
        return blind.hidden_ids(self.request.company, candidate_ids, job=job)

    def serialize(self, serializer_class, objs, *, many: bool, ids, job=None):
        ctx = {**self.get_serializer_context(), "hidden_ids": self.hidden_for(ids, job)}
        return serializer_class(objs, many=many, context=ctx).data


@extend_schema(
    tags=["candidates"],
    parameters=[
        OpenApiParameter("search", str, required=False, description="Name or title"),
        OpenApiParameter("skill", str, required=False),
        OpenApiParameter("job", int, required=False),
        OpenApiParameter("status", str, required=False, description="Application status"),
        OpenApiParameter("min_exp_months", int, required=False),
    ],
)
class CandidateViewSet(HiddenIdsMixin, AuditMixin, BaseCompanyViewSet):
    queryset = Candidate.objects.select_related("source").prefetch_related("skills")
    scope_distinct = True
    audit_object_type = "candidate"
    search_fields = ["full_name", "current_title"]
    ordering_fields = ["created_at", "total_exp_months", "full_name"]
    ordering = ["-created_at", "-id"]

    @property
    def module(self):
        return "screening" if self.action in ("screening", "rescreen") else "candidates"

    @property
    def action_permissions(self):
        return {
            "timeline": "read",
            "screening": "read",
            "rescreen": "override",
            "status_change": "update",
            "compare": "read",
        }

    def own_q(self, user):
        return Q(owner=user) | Q(applications__owner=user)

    def team_q(self, user):
        return Q(applications__team_id=user.team_id) if user.team_id else None

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return s.CandidateWriteSerializer
        if self.action == "retrieve":
            return s.CandidateDetailSerializer
        return s.CandidateListSerializer

    def get_queryset(self):
        qs = super().get_queryset().filter(deleted_at__isnull=True)
        if self.action == "retrieve":
            qs = qs.prefetch_related(
                "experience",
                "education",
                "projects",
                "files",
                Prefetch(
                    "applications",
                    queryset=Application.objects.select_related("job").prefetch_related(
                        "screening_results"
                    ),
                ),
            ).select_related("pool_entry")
        return qs

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        if p.get("skill"):
            qs = qs.filter(skills__normalized=p["skill"].strip().lower())
        if p.get("job"):
            qs = qs.filter(applications__job_id=p["job"])
        if p.get("status"):
            qs = qs.filter(applications__status=p["status"])
        if p.get("min_exp_months"):
            qs = qs.filter(total_exp_months__gte=int(p["min_exp_months"]))
        return qs.distinct()

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.filter_queryset(self.get_queryset()))
        data = self.serialize(s.CandidateListSerializer, page, many=True, ids=[c.pk for c in page])
        return self.get_paginated_response(data)

    def retrieve(self, request, *args, **kwargs):
        c = self.get_object()
        return Response(self.serialize(s.CandidateDetailSerializer, c, many=False, ids=[c.pk]))

    def perform_create(self, serializer):
        serializer.save(company=self.get_company(), owner=self.request.user)
        self._log("create", serializer.instance, {"full_name": serializer.instance.full_name})

    def perform_destroy(self, instance):
        if instance.applications.exists():
            raise APIError(
                "candidate_has_applications",
                "Candidates with applications are removed through a data deletion request.",
                409,
            )
        super().perform_destroy(instance)

    @extend_schema(summary="Full candidate timeline", responses=s.TimelineSerializer(many=True))
    @action(detail=True, methods=["get"])
    def timeline(self, request, pk=None):
        cand = self.get_object()
        events = cand.timeline.select_related("actor").order_by("-created_at", "-id")
        page = self.paginate_queryset(events)
        return self.get_paginated_response(s.TimelineSerializer(page, many=True).data)

    @extend_schema(
        summary="AI screening results (score, reasons, evidence) for this candidate",
        parameters=[OpenApiParameter("job", int, required=False)],
        responses=s.ScreeningResultSerializer(many=True),
    )
    @action(detail=True, methods=["get"])
    def screening(self, request, pk=None):
        cand = self.get_object()
        qs = ScreeningResult.objects.filter(
            company=request.company, application__candidate=cand
        ).select_related("application__job", "ai_result", "overridden_by")
        if request.query_params.get("job"):
            qs = qs.filter(application__job_id=request.query_params["job"])
        return paged(
            self,
            request,
            qs.order_by("-created_at", "-id"),
            lambda p: s.ScreeningResultSerializer(p, many=True).data,
        )

    @extend_schema(
        summary="Screen again on the latest CV (queued)",
        request=s.RescreenSerializer,
        responses={202: None},
    )
    @action(detail=True, methods=["post"])
    def rescreen(self, request, pk=None):
        from apps.candidates.tasks import screen_application

        cand = self.get_object()
        ser = s.RescreenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        app = cand.applications.filter(pk=ser.validated_data["application"]).first()
        if app is None:
            raise APIError("not_found", "Application not found.", 404)
        if app.status not in screening.SCREENABLE:
            raise APIError("not_screenable", "This application has moved past screening.", 409)
        transaction.on_commit(lambda: screen_application.delay(app.pk))
        return Response({"status": "queued"}, status=status.HTTP_202_ACCEPTED)

    @extend_schema(
        summary="Reject / hold / withdraw an application (reason required)",
        request=s.StatusChangeSerializer,
        responses=s.ApplicationBriefSerializer,
    )
    @action(detail=True, methods=["post"], url_path="status")
    def status_change(self, request, pk=None):
        cand = self.get_object()
        ser = s.StatusChangeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        app = cand.applications.select_related("job").filter(pk=v["application"]).first()
        if app is None:
            raise APIError("not_found", "Application not found.", 404)
        if not v["reason"].strip():
            raise APIError("reason_required", "Write why the status changes.")
        before = app.status
        try:
            change_status(app, v["status"], actor=request.user, reason=v["reason"].strip())
        except StatusChangeError as exc:
            raise APIError("invalid_status", str(exc)) from exc
        log_event(
            company=request.company,
            actor=request.user,
            action="application.status_change",
            obj=app,
            changes={"status": [before, v["status"]]},
            reason=v["reason"],
            request=request,
        )
        return Response(s.ApplicationBriefSerializer(app).data)

    @extend_schema(
        summary="Compare up to 4 candidates side by side",
        parameters=[
            OpenApiParameter("ids", str, required=True, description="Comma-separated, max 4"),
            OpenApiParameter("job", int, required=False, description="Use this job's results"),
        ],
        responses=s.CompareRowSerializer(many=True),
    )
    @action(detail=False, methods=["get"])
    def compare(self, request):
        try:
            ids = [int(x) for x in request.query_params.get("ids", "").split(",") if x.strip()]
        except ValueError as exc:
            raise APIError("invalid_ids", "ids must be numbers.") from exc
        if not 2 <= len(set(ids)) <= MAX_COMPARE:
            raise APIError("invalid_ids", f"Choose 2 to {MAX_COMPARE} candidates.")
        cands = list(
            self.get_queryset().filter(pk__in=ids).prefetch_related("education", "experience")
        )
        if len(cands) != len(set(ids)):
            raise APIError("not_found", "One or more candidates were not found.", 404)
        job = None
        if request.query_params.get("job"):
            job = Job.objects.filter(
                company=request.company, pk=request.query_params["job"]
            ).first()
            if job is None:
                raise APIError("not_found", "Job not found.", 404)
        rows_data = self.serialize(s.CandidateDetailSerializer, cands, many=True, ids=ids, job=job)
        results = ScreeningResult.objects.filter(
            company=request.company, application__candidate_id__in=ids
        ).select_related("application__job", "ai_result", "overridden_by")
        if job:
            results = results.filter(application__job=job)
        latest: dict[int, ScreeningResult] = {}
        for r in results.order_by("created_at", "id"):
            latest[r.application.candidate_id] = r
        keep = (
            "id",
            "full_name",
            "blind",
            "total_exp_months",
            "highest_qualification",
            "skills",
            "experience",
            "education",
            "current_title",
            "notice_days",
        )
        rows = [
            {
                "candidate": {k: row.get(k) for k in keep},
                "screening": (
                    s.ScreeningResultSerializer(latest[row["id"]]).data
                    if row["id"] in latest
                    else None
                ),
            }
            for row in rows_data
        ]
        rows.sort(key=lambda r: -(r["screening"] or {}).get("score", -1))
        return Response(rows)


@extend_schema(
    tags=["screening"],
    parameters=[
        OpenApiParameter("job", int, required=False),
        OpenApiParameter("final_decision", str, required=False),
    ],
)
class ScreeningResultViewSet(BaseCompanyReadOnlyViewSet):
    queryset = ScreeningResult.objects.select_related(
        "application__job", "ai_result", "overridden_by"
    ).order_by("-created_at", "-id")
    serializer_class = s.ScreeningResultSerializer
    module = "screening"
    scope_owner_field = "application__owner"
    scope_team_field = "application__team"
    action_permissions = {"override": "override"}

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        if p.get("job"):
            qs = qs.filter(application__job_id=p["job"])
        if p.get("final_decision"):
            qs = qs.filter(final_decision=p["final_decision"])
        return qs

    @extend_schema(
        summary="Change the AI decision (written reason required; audit logged)",
        request=s.OverrideSerializer,
        responses=s.ScreeningResultSerializer,
    )
    @action(detail=True, methods=["post"])
    def override(self, request, pk=None):
        result = self.get_object()
        ser = s.OverrideSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            result = screening.override(
                result,
                decision=ser.validated_data["decision"],
                reason=ser.validated_data["reason"],
                actor=request.user,
                request=request,
            )
        except screening.ScreeningError as exc:
            raise screening_error(exc) from exc
        return Response(s.ScreeningResultSerializer(self.get_queryset().get(pk=result.pk)).data)


@extend_schema(
    tags=["screening"],
    parameters=[OpenApiParameter("status", str, required=False)],
)
class CvFlagViewSet(AuditMixin, BaseCompanyViewSet):
    """Fake / copied CV flags for recruiter review."""

    queryset = CvFlag.objects.select_related("reviewed_by").order_by("-created_at", "-id")
    serializer_class = s.CvFlagSerializer
    module = "screening"
    http_method_names = ["get", "post", "head", "options"]
    action_permissions = {"create": "override", "review": "override"}
    audit_object_type = "cv_flag"

    def own_q(self, user):
        return Q(candidate__owner=user) | Q(candidate__applications__owner=user)

    scope_distinct = True

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs

    @extend_schema(
        summary="Confirm (fake / copied) or dismiss a flag, with a reason",
        request=s.CvFlagReviewSerializer,
        responses=s.CvFlagSerializer,
    )
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        flag = self.get_object()
        ser = s.CvFlagReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if flag.status != CvFlag.Status.OPEN:
            raise APIError("already_reviewed", "This flag has already been reviewed.", 409)
        flag.status = ser.validated_data["status"]
        flag.review_reason = ser.validated_data["reason"].strip()
        flag.reviewed_by, flag.reviewed_at = request.user, timezone.now()
        flag.save()
        log_event(
            company=request.company,
            actor=request.user,
            action="cv_flag.review",
            obj=flag,
            changes={"status": ["open", flag.status], "kind": flag.kind},
            reason=flag.review_reason,
            request=request,
        )
        return Response(s.CvFlagSerializer(flag, context=self.get_serializer_context()).data)


@extend_schema(tags=["candidates"], parameters=[OpenApiParameter("tag", str, required=False)])
class TalentPoolViewSet(HiddenIdsMixin, AuditMixin, BaseCompanyViewSet):
    queryset = TalentPoolEntry.objects.select_related("candidate").order_by("-created_at", "-id")
    serializer_class = s.TalentPoolSerializer
    module = "candidates"
    audit_object_type = "talent_pool"
    scope_distinct = True

    def own_q(self, user):
        return Q(added_by=user) | Q(candidate__owner=user) | Q(candidate__applications__owner=user)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if getattr(self, "swagger_fake_view", False) or not hasattr(self.request, "company"):
            return ctx
        ids = TalentPoolEntry.objects.filter(company=self.request.company).values_list(
            "candidate_id", flat=True
        )
        ctx["hidden_ids"] = self.hidden_for(list(ids))
        return ctx

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        tag = self.request.query_params.get("tag")
        if tag:
            qs = qs.filter(tags__icontains=tag.strip()[:40])
        return qs

    def perform_create(self, serializer):
        cand = serializer.validated_data["candidate"]
        if TalentPoolEntry.objects.filter(candidate=cand).exists():
            raise APIError("already_in_pool", "This candidate is already in the talent pool.", 409)
        serializer.save(company=self.get_company(), added_by=self.request.user)
        self._log("create", serializer.instance, {"candidate": cand.pk})
