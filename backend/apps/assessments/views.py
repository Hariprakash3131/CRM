"""M6 API (build guide Part D · M6). Staff: assessment library, tasks + test cases, assign,
attempts, report, review, plagiarism. Portal (candidate JWT): start, run, submit, events, finish."""

from __future__ import annotations

import uuid

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assessments import judge0
from apps.assessments import serializers as s
from apps.assessments.models import (
    Assessment,
    AssessmentAttempt,
    CodingProblem,
    PlagiarismMatch,
    Submission,
)
from apps.assessments.services import round2
from apps.assessments.services.round2 import Round2Error
from apps.platform.services.permissions import get_scopes
from common.audit import AuditMixin
from common.exceptions import APIError
from common.pagination import paged
from common.permissions import HasModulePermission, IsCandidateUser, IsStaffUser
from common.storage import upload_url
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet


def r2_error(exc: Round2Error) -> APIError:
    return APIError(exc.code, str(exc), exc.status)


# ================================================================== staff


@extend_schema(tags=["assessments"], parameters=[OpenApiParameter("role", str, required=False)])
class AssessmentViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Assessment.objects.order_by("role", "title")
    serializer_class = s.AssessmentSerializer
    module = "aptitude"
    audit_object_type = "assessment"
    action_permissions = {"languages": "read"}

    def filter_by_scope(self, qs):
        return qs  # shared library

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("role"):
            qs = qs.filter(role=self.request.query_params["role"])
        return qs

    @extend_schema(summary="Languages the code runner offers", responses={200: dict})
    @action(detail=False, methods=["get"])
    def languages(self, request):
        return Response([{"id": k, **v} for k, v in judge0.available_languages().items()])


@extend_schema(
    tags=["assessments"], parameters=[OpenApiParameter("assessment", int, required=False)]
)
class CodingProblemViewSet(AuditMixin, BaseCompanyViewSet):
    """Tasks with test cases (staff only; hidden cases are never sent to candidates)."""

    queryset = CodingProblem.objects.prefetch_related("test_cases").order_by("assessment", "order")
    serializer_class = s.CodingProblemSerializer
    module = "aptitude"
    audit_object_type = "coding_problem"

    def filter_by_scope(self, qs):
        return qs

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("assessment"):
            qs = qs.filter(assessment_id=self.request.query_params["assessment"])
        return qs

    def perform_destroy(self, instance):
        if instance.submissions.exists():
            raise APIError("task_used", "Candidates already answered this task.", 409)
        super().perform_destroy(instance)


@extend_schema(tags=["round2"], parameters=[OpenApiParameter("review_status", str, required=False)])
class Round2ViewSet(BaseCompanyReadOnlyViewSet):
    queryset = AssessmentAttempt.objects.select_related(
        "assessment", "application__candidate"
    ).order_by("-created_at", "-id")
    serializer_class = s.AttemptSerializer
    module = "interviews"
    scope_owner_field = "application__owner"
    scope_team_field = "application__team"
    action_permissions = {"assign": "create", "review": "update", "report": "read"}

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("review_status"):
            qs = qs.filter(review_status=self.request.query_params["review_status"])
        return qs

    @extend_schema(
        summary="Assign a Round 2 test (candidate passed Round 1)",
        request=s.AssignSerializer,
        responses={201: s.AttemptSerializer},
    )
    @action(detail=False, methods=["post"])
    def assign(self, request):
        ser = s.AssignSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        try:
            attempt = round2.assign(
                ser.validated_data["application"],
                ser.validated_data["assessment"],
                actor=request.user,
            )
        except Round2Error as exc:
            raise r2_error(exc) from exc
        return Response(s.AttemptSerializer(attempt).data, status=201)

    @extend_schema(
        summary="Round 2 report: scores, test cases, AI evaluation, flags", responses={200: dict}
    )
    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        attempt = self.get_object()
        rep = getattr(attempt, "report", None)
        subs = attempt.submissions.filter(is_final=True).order_by("created_at")
        return Response(
            {
                "attempt": s.AttemptSerializer(attempt).data,
                "report": (
                    None
                    if rep is None
                    else {
                        "score": float(rep.score),
                        "passed": rep.passed,
                        "summary": rep.summary,
                        "details": rep.details,
                        "ai_result": rep.ai_result_id,
                    }
                ),
                "submissions": [
                    {
                        "id": x.pk,
                        "problem": x.problem_id,
                        "language_id": x.language_id,
                        "status": x.status,
                        "passed": x.passed,
                        "total": x.total,
                        "score": float(x.score) if x.score is not None else None,
                        "error": x.error,
                        "code": x.code,
                        "results": x.results,
                        "created_at": x.created_at,
                        "plagiarism_flagged": x.plagiarism.filter(flagged=True).exists(),
                    }
                    for x in subs
                ],
                "events": list(
                    attempt.integrity_events.order_by("occurred_at").values(
                        "kind", "occurred_at", "detail"
                    )
                ),
            }
        )

    @extend_schema(
        summary="Recruiter decision with a reason (audit logged)",
        request=s.Round2ReviewSerializer,
        responses=s.AttemptSerializer,
    )
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        ser = s.Round2ReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            attempt = round2.review(
                self.get_object(), actor=request.user, request=request, **ser.validated_data
            )
        except Round2Error as exc:
            raise r2_error(exc) from exc
        return Response(s.AttemptSerializer(attempt).data)


@extend_schema(tags=["round2"])
class SubmissionPlagiarismView(APIView):
    """GET /submissions/{id}/plagiarism: matches with other candidates' code."""

    permission_classes = [IsAuthenticated, IsStaffUser, HasModulePermission]
    module = "interviews"
    permission_action = "read"

    @extend_schema(responses=s.PlagiarismSerializer(many=True))
    def get(self, request, pk: int):
        sub = (
            Submission.objects.filter(company_id=request.company.pk, pk=pk)
            .select_related("attempt__application")
            .first()
        )
        scopes = get_scopes(request.user, "interviews", "read")
        if sub is None or (
            "all" not in scopes and sub.attempt.application.owner_id != request.user.pk
        ):
            raise APIError("not_found", "Submission not found.", 404)
        matches = (
            PlagiarismMatch.objects.filter(submission=sub)
            .select_related("other_submission__attempt__application")
            .order_by("-similarity")
        )
        return paged(self, request, matches, lambda p: s.PlagiarismSerializer(p, many=True).data)


# ================================================================== candidate portal


class PortalMixin:
    permission_classes = [IsAuthenticated, IsCandidateUser]

    def my_attempts(self, request):
        return AssessmentAttempt.objects.filter(
            company_id=request.company.pk, application__candidate__user=request.user
        ).select_related("assessment", "application__job")

    def my_attempt(self, request, pk) -> AssessmentAttempt:
        attempt = self.my_attempts(request).filter(pk=pk).first()
        if attempt is None:
            raise APIError("not_found", "Test not found.", 404)
        return attempt


def candidate_state(attempt) -> dict:
    from django.utils import timezone

    attempt.refresh_from_db()
    live = attempt.status == "in_progress"
    last = {}
    for sub in attempt.submissions.order_by("created_at", "id"):
        last[(sub.problem_id, sub.is_final)] = sub
    return {
        "id": attempt.pk,
        "title": attempt.assessment.title,
        "status": attempt.status,
        "duration_min": attempt.assessment.duration_min,
        "seconds_left": (
            max(0, int((attempt.deadline_at - timezone.now()).total_seconds())) if live else None
        ),
        "tasks": round2.problems_for_candidate(attempt) if live else [],
        "last_run": {p: round2.public_result(x) for (p, f), x in last.items() if not f},
        "last_submit": {p: round2.public_result(x) for (p, f), x in last.items() if f},
    }


@extend_schema(tags=["portal-round2"])
class PortalRound2ListView(PortalMixin, APIView):
    @extend_schema(summary="My Round 2 tests", responses=s.AttemptSerializer(many=True))
    def get(self, request):
        return paged(
            self,
            request,
            self.my_attempts(request).order_by("-id"),
            lambda p: s.AttemptSerializer(p, many=True).data,
        )


@extend_schema(tags=["portal-round2"])
class PortalRound2View(PortalMixin, APIView):
    @extend_schema(
        summary="State: tasks (visible examples only), timer, last results", responses={200: dict}
    )
    def get(self, request, pk: int):
        return Response(candidate_state(self.my_attempt(request, pk)))


@extend_schema(tags=["portal-round2"])
class PortalRound2StartView(PortalMixin, APIView):
    @extend_schema(summary="Start the timer", request=None, responses={200: dict})
    def post(self, request, pk: int):
        try:
            attempt = round2.start(self.my_attempt(request, pk))
        except Round2Error as exc:
            raise r2_error(exc) from exc
        return Response(candidate_state(attempt))


@extend_schema(tags=["portal-round2"])
class PortalRound2EventsView(PortalMixin, APIView):
    @extend_schema(
        summary="Log copy / paste / tab switch / full-screen exit",
        request=s.EventSerializer,
        responses={201: None},
    )
    def post(self, request, pk: int):
        ser = s.EventSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            round2.log_integrity(self.my_attempt(request, pk), **ser.validated_data)
        except Round2Error as exc:
            raise r2_error(exc) from exc
        return Response(status=201)


@extend_schema(tags=["portal-round2"])
class PortalRound2FinishView(PortalMixin, APIView):
    @extend_schema(
        summary="Finish the test (report is built in the background)",
        request=None,
        responses={200: dict},
    )
    def post(self, request, pk: int):
        try:
            attempt = round2.finish(self.my_attempt(request, pk))
        except Round2Error as exc:
            raise r2_error(exc) from exc
        return Response(candidate_state(attempt))


@extend_schema(tags=["portal-round2"])
class PortalRound2UploadView(PortalMixin, APIView):
    @extend_schema(
        summary="Upload URL for a project file", request=s.UploadSerializer, responses={200: dict}
    )
    def post(self, request, pk: int):
        attempt = self.my_attempt(request, pk)
        ser = s.UploadSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if attempt.status != "in_progress":
            raise APIError("not_in_progress", "The test is not in progress.", 409)
        ct = ser.validated_data["content_type"]
        ext = {"application/zip": "zip", "application/pdf": "pdf", "text/plain": "txt"}[ct]
        path = f"companies/{attempt.company_id}/round2/{attempt.pk}/{uuid.uuid4().hex}.{ext}"
        return Response(upload_url(path, content_type=ct))


class _SubmitBase(PortalMixin, APIView):
    final = False
    serializer = s.RunSerializer

    def post(self, request):
        ser = self.serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        attempt = self.my_attempt(request, v["attempt"])
        problem = attempt.assessment.problems.filter(pk=v["problem"]).first()
        if problem is None:
            raise APIError("not_found", "Task not found.", 404)
        try:
            sub = round2.create_submission(
                attempt,
                problem,
                final=self.final,
                language_id=v.get("language_id", 0),
                code=v.get("code", ""),
                stdin=v.get("stdin") if not self.final else None,
                file_path=v.get("file_path", ""),
            )
        except Round2Error as exc:
            raise r2_error(exc) from exc
        sub.refresh_from_db()  # eager mode (tests) has already evaluated it
        return Response(round2.public_result(sub), status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["portal-round2"])
class PortalRunView(_SubmitBase):
    final = False

    @extend_schema(
        summary="Run against the visible examples (not scored)",
        request=s.RunSerializer,
        responses={202: dict},
    )
    def post(self, request):
        return super().post(request)


@extend_schema(tags=["portal-round2"])
class PortalSubmitView(_SubmitBase):
    final = True
    serializer = s.SubmitSerializer

    @extend_schema(
        summary="Submit: all test cases incl. hidden (scored); written tasks are "
        "scored by the AI against the rubric",
        request=s.SubmitSerializer,
        responses={202: dict},
    )
    def post(self, request):
        return super().post(request)


@extend_schema(tags=["portal-round2"])
class PortalSubmissionView(PortalMixin, APIView):
    @extend_schema(summary="Poll a run / submit result", responses={200: dict})
    def get(self, request, pk: int):
        sub = Submission.objects.filter(
            company_id=request.company.pk, pk=pk, attempt__application__candidate__user=request.user
        ).first()
        if sub is None:
            raise APIError("not_found", "Submission not found.", 404)
        return Response(round2.public_result(sub))
