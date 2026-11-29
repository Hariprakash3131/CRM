"""M4 API (build guide Part D · M4). Staff: question bank, tests, invites, attempts, review.
Portal (candidate, no login): the invite token opens the test; attempt calls send it back in
the X-Test-Token header."""

from __future__ import annotations

import uuid

from django.db.models import ProtectedError
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.aptitude import serializers as s
from apps.aptitude.models import AptitudeTest, Question, ReviewStatus, TestAttempt
from apps.aptitude.services import bank, engine
from apps.aptitude.services.engine import TestError
from apps.jobs.models import Application
from apps.platform.services.audit import log_event
from common.audit import AuditMixin
from common.exceptions import APIError
from common.storage import download_url, upload_url
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet

RULES = [
    "Camera, microphone and full-screen share stay on for the whole test.",
    "Stay in full screen; do not switch tabs or windows; no copy / paste.",
    "Only you may be in the camera view; no phones, no talking.",
    "Violation 1: warning. Violation 2: final warning. Violation 3: the test stops and a "
    "recruiter reviews it.",
    "Each violation is saved with the time and a short clip. A person reviews flagged tests.",
]


def api_error(exc: TestError) -> APIError:
    return APIError(exc.code, str(exc), exc.status)


# ================================================================== staff


@extend_schema(
    tags=["aptitude"],
    parameters=[
        OpenApiParameter("difficulty", str, required=False),
        OpenApiParameter("topic", str, required=False),
    ],
)
class QuestionViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Question.objects.order_by("-created_at", "-id")
    serializer_class = s.QuestionSerializer
    module = "aptitude"
    action_permissions = {"import_csv": "create"}
    audit_object_type = "question"
    search_fields = ["text", "topic"]

    def filter_by_scope(self, qs):
        return qs  # the question bank is shared by the company

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        for key in ("difficulty", "topic"):
            if self.request.query_params.get(key):
                qs = qs.filter(**{key: self.request.query_params[key]})
        return qs

    def perform_create(self, serializer):
        serializer.save(company=self.get_company(), created_by=self.request.user)
        self._log("create", serializer.instance, {"topic": serializer.instance.topic})

    def perform_destroy(self, instance):
        try:
            super().perform_destroy(instance)
        except ProtectedError as exc:
            raise APIError("question_used", "Used in a test: deactivate it instead.", 409) from exc

    @extend_schema(
        summary="Import questions from CSV (all rows or none)",
        request={"multipart/form-data": s.QuestionImportSerializer},
        responses=s.ImportResultSerializer,
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        parser_classes=[MultiPartParser, FormParser],
    )
    def import_csv(self, request):
        ser = s.QuestionImportSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            result = bank.import_csv(
                request.company, ser.validated_data["file"].read(), actor=request.user
            )
        except TestError as exc:
            raise api_error(exc) from exc
        log_event(
            company=request.company,
            actor=request.user,
            action="question.import",
            changes={"created": result["created"], "errors": len(result["errors"])},
            request=request,
        )
        return Response(result, status=201 if result["created"] else 400)


@extend_schema(tags=["aptitude"])
class AptitudeTestViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = AptitudeTest.objects.order_by("-created_at", "-id")
    serializer_class = s.AptitudeTestSerializer
    module = "aptitude"
    action_permissions = {"invite": "update"}
    audit_object_type = "aptitude_test"

    def filter_by_scope(self, qs):
        return qs

    @extend_schema(
        summary="Invite shortlisted candidates (link by email / WhatsApp)",
        request=s.InviteSerializer,
        responses=s.InviteResultSerializer(many=True),
    )
    @action(detail=True, methods=["post"])
    def invite(self, request, pk=None):
        test = self.get_object()
        ser = s.InviteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        apps = {
            a.pk: a
            for a in Application.objects.filter(
                company=request.company, pk__in=ser.validated_data["applications"]
            ).select_related("candidate", "job")
        }
        results = []
        for app_id in ser.validated_data["applications"]:
            app = apps.get(app_id)
            if app is None:
                results.append(
                    {
                        "application": app_id,
                        "invite": None,
                        "expires_at": None,
                        "error": "Application not found.",
                    }
                )
                continue
            try:
                inv, _ = bank.invite(test, app, actor=request.user)
            except TestError as exc:
                results.append(
                    {"application": app_id, "invite": None, "expires_at": None, "error": str(exc)}
                )
                continue
            results.append(
                {
                    "application": app_id,
                    "invite": inv.pk,
                    "expires_at": inv.expires_at,
                    "error": None,
                }
            )
        log_event(
            company=request.company,
            actor=request.user,
            action="aptitude_test.invite",
            obj=test,
            changes={"applications": ser.validated_data["applications"]},
            request=request,
        )
        return Response(results)


@extend_schema(
    tags=["proctoring"],
    parameters=[
        OpenApiParameter("review_status", str, required=False),
        OpenApiParameter("test", int, required=False),
    ],
)
class AttemptViewSet(BaseCompanyReadOnlyViewSet):
    """Attempts with score, integrity and review (proctoring.read / proctoring.review)."""

    queryset = TestAttempt.objects.select_related(
        "invite__test", "invite__application__candidate"
    ).order_by("-started_at", "-id")
    serializer_class = s.AttemptListSerializer
    module = "proctoring"
    scope_owner_field = "invite__application__owner"
    scope_team_field = "invite__application__team"
    action_permissions = {"review": "review", "report": "read", "evidence": "read"}

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        if p.get("review_status"):
            qs = qs.filter(review_status=p["review_status"])
        if p.get("test"):
            qs = qs.filter(invite__test_id=p["test"])
        return qs

    @extend_schema(
        summary="Report: score, answers, time per question, violation timeline",
        responses={200: dict},
    )
    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        return Response(engine.report(self.get_object()))

    @extend_schema(
        summary="Valid / Malpractice with a reason (required before any rejection)",
        request=s.ReviewSerializer,
        responses={200: dict},
    )
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        attempt = self.get_object()
        ser = s.ReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            attempt = engine.review(
                attempt, actor=request.user, request=request, **ser.validated_data
            )
        except TestError as exc:
            raise api_error(exc) from exc
        attempt = self.get_queryset().get(pk=attempt.pk)
        return Response(engine.report(attempt))

    @extend_schema(
        summary="Short-lived link to a violation clip / screenshot (audit logged)",
        parameters=[
            OpenApiParameter("violation", int, required=True),
            OpenApiParameter("kind", str, required=True, enum=["clip", "screenshot"]),
        ],
        responses={200: dict},
    )
    @action(detail=True, methods=["get"])
    def evidence(self, request, pk=None):
        attempt = self.get_object()
        ser = s.ClipViewSerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        v = attempt.violations.filter(pk=ser.validated_data["violation"]).first()
        path = getattr(v, f"{ser.validated_data['kind']}_path", "") if v else ""
        if not path or v.clip_deleted_at:
            raise APIError("not_found", "No file for this violation (or it was deleted).", 404)
        log_event(
            company=request.company,
            actor=request.user,
            action="recording.view",
            obj=v,
            changes={"kind": ser.validated_data["kind"], "attempt": attempt.pk},
            request=request,
        )  # rule 7: every clip view is audited
        return Response({"url": download_url(path), "expires_in": 300})


@extend_schema(tags=["proctoring"])
class ReviewQueueViewSet(AttemptViewSet):
    """Finished attempts with violations, waiting for a recruiter (oldest first)."""

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(review_status=ReviewStatus.PENDING, status__in=engine.FINISHED)
            .order_by("submitted_at", "id")
        )


# ================================================================== portal (candidate)


class PortalMixin:
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "portal_test"

    def by_token(self, token: str, **kw):
        try:
            return engine.attempt_for_token(token, **kw)
        except TestError as exc:
            raise api_error(exc) from exc

    def by_header(self, request, pk: int):
        attempt = self.by_token(request.headers.get("X-Test-Token", ""), allow_expired_invite=True)
        if attempt.pk != int(pk):
            raise APIError("invalid_token", "This test link is not valid.", 404)
        return attempt


def portal_state(attempt) -> dict:
    attempt.refresh_from_db()
    test = attempt.invite.test
    pre = getattr(attempt, "precheck", None)
    problems = engine.precheck_problems(pre)
    live = attempt.status == engine.S.IN_PROGRESS
    return {
        "attempt_id": attempt.pk,
        "test": test.name,
        "duration_min": test.duration_min,
        "question_count": sum(int(v) for v in (test.counts_by_difficulty or {}).values()),
        "status": attempt.status,
        "expires_at": attempt.invite.expires_at,
        "precheck_passed": not problems,
        "precheck_problems": problems,
        "consent_given": engine.has_consent(attempt),
        "rules": RULES,
        "deadline_at": attempt.deadline_at if live else None,
        "seconds_left": (
            max(0, int((attempt.deadline_at - timezone.now()).total_seconds())) if live else None
        ),
        "questions": engine.paper(attempt) if live else [],
    }


TOKEN = OpenApiParameter("X-Test-Token", str, location=OpenApiParameter.HEADER, required=True)


class PortalTestView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"], summary="Open the test link", responses=s.PortalTestSerializer
    )
    def get(self, request, token: str):
        attempt = self.by_token(token)
        if not attempt.invite.opened_at:
            attempt.invite.opened_at = timezone.now()
            attempt.invite.save(update_fields=["opened_at", "updated_at"])
        return Response(portal_state(attempt))


class PortalPrecheckView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Camera / microphone / screen share / full screen / ID photo check",
        request=s.PrecheckSerializer,
        responses=s.PortalTestSerializer,
    )
    def post(self, request, token: str):
        attempt = self.by_token(token)
        ser = s.PrecheckSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        photo = v.get("id_photo_path", "")
        if photo and not photo.startswith(f"companies/{attempt.company_id}/attempts/{attempt.pk}/"):
            raise APIError("invalid_path", "Upload the ID photo with clip-url first.")
        try:
            engine.precheck(
                attempt,
                camera=v["camera"],
                microphone=v["microphone"],
                screen_share=v["screen_share"],
                fullscreen=v["fullscreen"],
                id_photo_path=photo,
                id_match_score=v.get("id_match_score"),
            )
        except TestError as exc:
            raise api_error(exc) from exc
        return Response(portal_state(attempt))


class PortalConsentView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Accept rules and recording consent",
        request=s.TestConsentSerializer,
        responses=s.PortalTestSerializer,
    )
    def post(self, request, token: str):
        attempt = self.by_token(token)
        ser = s.TestConsentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            engine.record_consent(attempt, request=request, **ser.validated_data)
        except TestError as exc:
            raise api_error(exc) from exc
        return Response(portal_state(attempt))


class PortalStartView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Start (refused until the precheck passed and consent is given)",
        request=None,
        responses=s.PortalTestSerializer,
    )
    def post(self, request, token: str):
        attempt = self.by_token(token)
        try:
            engine.start(attempt)
        except TestError as exc:
            raise api_error(exc) from exc
        return Response(portal_state(attempt))


class PortalAttemptView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Resume: state, timer and questions",
        parameters=[TOKEN],
        responses=s.PortalTestSerializer,
    )
    def get(self, request, pk: int):
        return Response(portal_state(self.by_header(request, pk)))


class PortalAnswerView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Save an answer (only while in progress)",
        parameters=[TOKEN],
        request=s.AnswerSerializer,
        responses={200: dict},
    )
    def post(self, request, pk: int):
        attempt = self.by_header(request, pk)
        ser = s.AnswerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        try:
            engine.save_answer(
                attempt, question_id=v["question"], value=v["answer"], time_ms=v["time_ms"]
            )
        except TestError as exc:
            raise api_error(exc) from exc
        return Response({"saved": True})


class PortalViolationView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Report a violation; the server decides warning / final / freeze",
        parameters=[TOKEN],
        request=s.ViolationReportSerializer,
        responses={201: s.ViolationResultSerializer},
    )
    def post(self, request, pk: int):
        attempt = self.by_header(request, pk)
        ser = s.ViolationReportSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            violation, action_ = engine.record_violation(attempt, **ser.validated_data)
        except TestError as exc:
            raise api_error(exc) from exc
        attempt.refresh_from_db()
        return Response(
            {
                "violation": violation.pk,
                "action": action_,
                "strikes": attempt.strikes,
                "status": attempt.status,
            },
            status=201,
        )


class PortalUploadUrlView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Short-lived upload URL for a clip, screenshot or the ID photo",
        parameters=[TOKEN],
        request=s.UploadUrlSerializer,
        responses=s.UploadUrlResultSerializer,
    )
    def post(self, request, pk: int):
        attempt = self.by_header(request, pk)
        ser = s.UploadUrlSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        ext = v["content_type"].split("/")[1]
        path = (
            f"companies/{attempt.company_id}/attempts/{attempt.pk}/{v['kind']}-"
            f"{uuid.uuid4().hex}.{ext}"
        )
        if v["kind"] == "id_photo":
            if attempt.status not in (engine.S.NOT_STARTED, engine.S.PRECHECK):
                raise APIError("already_started", "The test has already started.", 409)
        else:
            violation = attempt.violations.filter(pk=v["violation"]).first()
            if violation is None:
                raise APIError("not_found", "Violation not found.", 404)
            field = f"{v['kind']}_path"
            if getattr(violation, field):
                raise APIError("already_uploaded", "Evidence already uploaded.", 409)
            setattr(violation, field, path)
            violation.save(update_fields=[field, "updated_at"])
        return Response(upload_url(path, content_type=v["content_type"]))


class PortalSubmitView(PortalMixin, APIView):
    @extend_schema(
        tags=["portal-tests"],
        summary="Submit (auto-marked on the server)",
        parameters=[TOKEN],
        request=None,
        responses=s.PortalTestSerializer,
    )
    def post(self, request, pk: int):
        attempt = self.by_header(request, pk)
        try:
            engine._check_live(attempt)
        except TestError as exc:
            if exc.code != "time_over":
                raise api_error(exc) from exc
        engine.finish(
            attempt,
            status=(
                engine.S.SUBMITTED
                if attempt.deadline_at and (timezone.now() <= attempt.deadline_at + engine.GRACE)
                else engine.S.EXPIRED
            ),
        )
        return Response(portal_state(attempt))
