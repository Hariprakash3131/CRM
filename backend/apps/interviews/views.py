"""M5 API (build guide Part D · M5): availability, slots, interviews, scorecard, recordings,
candidate portal (slots, booking, AI interview) and the Azure Speech token."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.interviews import serializers as s
from apps.interviews.models import (
    Interview,
    InterviewerAvailability,
    InterviewSlot,
    InterviewStatus,
    Recording,
)
from apps.interviews.services import ai_interview, booking, speech
from apps.interviews.services.booking import ScheduleError, SlotTaken
from apps.platform.services.audit import log_event
from common.audit import AuditMixin
from common.exceptions import APIError
from common.pagination import paged
from common.permissions import IsCandidateUser
from common.storage import download_url, upload_url
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet


def schedule_error(exc: ScheduleError) -> APIError:
    return APIError(exc.code, str(exc), exc.status)


# ================================================================== staff


@extend_schema(tags=["interviews"])
class AvailabilityViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = InterviewerAvailability.objects.order_by("start_at")
    serializer_class = s.AvailabilitySerializer
    module = "interviews"
    scope_owner_field = "interviewer"
    audit_object_type = "availability"

    @property
    def action_permissions(self):
        return {
            "create": "update",
            "partial_update": "update",
            "update": "update",
            "destroy": "update",
        }

    def assigned_q(self, user):
        return Q(interviewer=user)

    def perform_create(self, serializer):
        interviewer = serializer.validated_data.get("interviewer") or self.request.user
        scopes = getattr(self.request, "permission_scopes", set())
        if interviewer != self.request.user and "all" not in scopes:
            raise APIError("permission_denied", "You can only set your own availability.", 403)
        serializer.save(company=self.get_company(), interviewer=interviewer)
        self._log("create", serializer.instance, {"interviewer": interviewer.pk})


@extend_schema(
    tags=["interviews"],
    parameters=[
        OpenApiParameter("round", str, required=False),
        OpenApiParameter("job", int, required=False),
        OpenApiParameter("free", bool, required=False),
    ],
)
class SlotViewSet(mixins.DestroyModelMixin, BaseCompanyReadOnlyViewSet):
    queryset = InterviewSlot.objects.order_by("start_at", "id")
    serializer_class = s.SlotSerializer
    module = "interviews"
    action_permissions = {"generate": "create", "destroy": "update"}

    def filter_by_scope(self, qs):
        return qs  # slots are shared company calendar data

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        if p.get("round"):
            qs = qs.filter(round=p["round"])
        if p.get("job"):
            qs = qs.filter(Q(job_id=p["job"]) | Q(job__isnull=True))
        if p.get("free") in ("1", "true"):
            qs = qs.filter(is_booked=False)
        return qs

    def perform_destroy(self, instance):
        if instance.is_booked:
            raise APIError("slot_booked", "This slot is booked; move the interview first.", 409)
        instance.delete()

    @extend_schema(
        summary="Cut working hours into slots (inside interviewer availability)",
        request=s.GenerateSlotsSerializer,
        responses={201: s.SlotSerializer(many=True)},
    )
    @action(detail=False, methods=["post"])
    def generate(self, request):
        ser = s.GenerateSlotsSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        try:
            slots = booking.generate_slots(request.company, **ser.validated_data)
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(s.SlotSerializer(slots, many=True).data, status=201)


@extend_schema(
    tags=["interviews"],
    parameters=[
        OpenApiParameter("status", str, required=False),
        OpenApiParameter("round", str, required=False),
        OpenApiParameter("application", int, required=False),
        OpenApiParameter(
            "date_from",
            OpenApiTypes.DATE,
            required=False,
            description="Scheduled on or after (IST)",
        ),
        OpenApiParameter(
            "date_to", OpenApiTypes.DATE, required=False, description="Scheduled on or before (IST)"
        ),
    ],
)
class InterviewViewSet(AuditMixin, mixins.CreateModelMixin, BaseCompanyReadOnlyViewSet):
    queryset = Interview.objects.select_related(
        "application__candidate", "application__job"
    ).order_by("-scheduled_at", "-id")
    serializer_class = s.InterviewSerializer
    module = "interviews"
    scope_owner_field = "application__owner"
    scope_team_field = "application__team"
    audit_object_type = "interview"
    action_permissions = {"reschedule": "update", "no_show": "update", "scorecard": "read"}

    def assigned_q(self, user):
        return Q(interviewer=user)

    def perform_create(self, serializer):
        """Human interviews (Round 2 / HR) start waiting for a slot."""
        serializer.save(company=self.get_company(), status=InterviewStatus.PENDING_SLOT)
        self._log("create", serializer.instance, {"round": serializer.instance.round})

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        p = self.request.query_params
        for key in ("status", "round", "application"):
            if p.get(key):
                qs = qs.filter(**{key: p[key]})
        # calendar weeks: whole days in the company's time zone (IST)
        for key, lookup, shift in (("date_from", "gte", 0), ("date_to", "lt", 1)):
            if p.get(key):
                day = parse_date(p[key])
                if day is None:
                    raise APIError("invalid_date", f"{key} must be YYYY-MM-DD.", 400)
                edge = timezone.make_aware(datetime.combine(day + timedelta(days=shift), time.min))
                qs = qs.filter(**{f"scheduled_at__{lookup}": edge})
        return qs

    @extend_schema(
        summary="Recruiter moves the interview (reason; does not use the "
        "candidate's reschedule)",
        request=s.StaffRescheduleSerializer,
        responses=s.InterviewSerializer,
    )
    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        itv = self.get_object()
        ser = s.StaffRescheduleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            itv = booking.reschedule_by_staff(
                itv,
                slot_id=ser.validated_data["slot"],
                reason=ser.validated_data["reason"],
                actor=request.user,
                request=request,
            )
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(s.InterviewSerializer(self.get_queryset().get(pk=itv.pk)).data)

    @extend_schema(
        summary="Mark no-show (1st: one more slot; 2nd: No-show)",
        request=None,
        responses=s.InterviewSerializer,
    )
    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        try:
            itv = booking.mark_no_show(self.get_object(), actor=request.user, request=request)
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(s.InterviewSerializer(self.get_queryset().get(pk=itv.pk)).data)

    @extend_schema(
        summary="Scorecard, questions with scored answers, transcript, recordings",
        responses={200: dict},
    )
    @action(detail=True, methods=["get"])
    def scorecard(self, request, pk=None):
        itv = self.get_object()
        card = getattr(itv, "scorecard", None)
        questions = []
        for q in itv.ai_questions.order_by("order", "id").select_related("answer__ai_result"):
            a = getattr(q, "answer", None)
            out = (a.ai_result.output if a and a.ai_result else None) or {}
            questions.append(
                {
                    "id": q.pk,
                    "text": q.text,
                    "topic": q.topic,
                    "source": q.source,
                    "parent": q.parent_id,
                    "transcript": a.transcript if a else None,
                    "score": float(a.score) if a and a.score is not None else None,
                    "dimensions": out.get("dimensions"),
                    "reason": out.get("reason"),
                    "evidence": out.get("evidence", []),
                    "ai_result": a.ai_result_id if a else None,
                }
            )
        transcript = getattr(itv, "transcript", None)
        return Response(
            {
                "interview": s.InterviewSerializer(itv).data,
                "scorecard": s.ScorecardSerializer(card).data if card else None,
                "questions": questions,
                "transcript": (
                    {
                        "text": transcript.text,
                        "language": transcript.language,
                        "recording": transcript.recording_id,
                    }
                    if transcript
                    else None
                ),
                "recordings": s.RecordingSerializer(
                    itv.recordings.filter(deleted_at__isnull=True), many=True
                ).data,
            }
        )


@extend_schema(tags=["interviews"])
class RecordingViewSet(BaseCompanyReadOnlyViewSet):
    """GET /recordings/{id}: a 5-minute link to the file. Every view is audit logged (rule 7)."""

    queryset = Recording.objects.filter(deleted_at__isnull=True).select_related("interview")
    serializer_class = s.RecordingSerializer
    module = "recordings"
    scope_owner_field = "interview__application__owner"

    def assigned_q(self, user):
        return Q(interview__interviewer=user)

    @extend_schema(responses={200: dict})
    def retrieve(self, request, *args, **kwargs):
        rec = self.get_object()
        log_event(
            company=request.company,
            actor=request.user,
            action="recording.view",
            obj=rec,
            changes={"interview": rec.interview_id},
            request=request,
        )
        return Response(
            {**s.RecordingSerializer(rec).data, "url": download_url(rec.path), "expires_in": 300}
        )


class SpeechTokenView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["interviews"],
        summary="Azure Speech token (10 minutes) for the browser",
        responses=s.SpeechTokenSerializer,
    )
    def get(self, request):
        try:
            return Response(speech.token())
        except speech.SpeechUnavailable as exc:
            raise APIError("speech_unavailable", str(exc), 503) from exc


# ================================================================== candidate portal


class PortalInterviewMixin:
    permission_classes = [IsAuthenticated, IsCandidateUser]

    def mine(self, request):
        return Interview.objects.filter(
            company_id=request.company.pk, application__candidate__user=request.user
        ).select_related("application__job__company", "application__candidate")

    def get_mine(self, request, pk) -> Interview:
        itv = self.mine(request).filter(pk=pk).first()
        if itv is None:
            raise APIError("not_found", "Interview not found.", 404)
        return itv


@extend_schema(tags=["portal-interviews"])
class PortalInterviewListView(PortalInterviewMixin, APIView):
    @extend_schema(summary="My interviews", responses=s.InterviewSerializer(many=True))
    def get(self, request):
        qs = self.mine(request).order_by("-created_at")
        return paged(self, request, qs, lambda p: s.InterviewSerializer(p, many=True).data)


@extend_schema(tags=["portal-interviews"])
class PortalSlotsView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Free slots for one of my interviews",
        parameters=[OpenApiParameter("interview", int, required=True)],
        responses=s.SlotSerializer(many=True),
    )
    def get(self, request):
        itv = self.get_mine(request, request.query_params.get("interview") or 0)
        return Response(s.SlotSerializer(booking.free_slots(itv, limit=30), many=True).data)


@extend_schema(tags=["portal-interviews"])
class PortalBookView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Book a slot", request=s.SlotPickSerializer, responses=s.InterviewSerializer
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.SlotPickSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if itv.status != InterviewStatus.PENDING_SLOT:
            raise APIError("not_waiting", "This interview is not waiting for a slot.", 409)
        try:
            itv = booking.book_slot(
                itv, ser.validated_data["slot"], actor=request.user, via="portal"
            )
        except SlotTaken as exc:
            raise APIError("slot_taken", "That slot is no longer free.", 409) from exc
        return Response(s.InterviewSerializer(itv).data)


@extend_schema(tags=["portal-interviews"])
class PortalRescheduleView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Reschedule (once)", request=s.SlotPickSerializer, responses=s.InterviewSerializer
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.SlotPickSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            itv = booking.reschedule_by_candidate(
                itv, ser.validated_data["slot"], actor=request.user
            )
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(s.InterviewSerializer(itv).data)


@extend_schema(tags=["portal-interviews"])
class AIInterviewView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="AI interview state: timer and the current question", responses=s.AIStateSerializer
    )
    def get(self, request, pk: int):
        return Response(ai_interview.state(self.get_mine(request, pk)))


@extend_schema(tags=["portal-interviews"])
class AIInterviewStartView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Start: questions from the job and the CV (8–12)",
        request=s.StartSerializer,
        responses=s.AIStateSerializer,
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.StartSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            itv = ai_interview.start(
                itv,
                user=request.user,
                request=request,
                recording_consent=ser.validated_data["recording_consent"],
            )
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(ai_interview.state(itv))


@extend_schema(tags=["portal-interviews"])
class AIInterviewAnswerView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Answer the current question (scored by the AI with a reason)",
        request=s.AIAnswerSerializer,
        responses=s.AIStateSerializer,
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.AIAnswerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        try:
            ai_interview.answer(
                itv,
                question_id=v["question"],
                transcript=v["transcript"],
                duration_s=v["duration_s"],
            )
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(ai_interview.state(itv))


@extend_schema(tags=["portal-interviews"])
class AIInterviewFinishView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Finish: scorecard 35/25/20/10/10, Pass ≥ 60%",
        request=None,
        responses=s.AIStateSerializer,
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        try:
            ai_interview.finish(itv)
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(ai_interview.state(itv))


@extend_schema(tags=["portal-interviews"])
class AIRecordingUrlView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Upload URL for the recording (only after recording consent)",
        request=s.RecordingUrlSerializer,
        responses={200: dict},
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.RecordingUrlSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ct = ser.validated_data["content_type"]
        try:
            path = ai_interview.recording_path(itv, ct)
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(upload_url(path, content_type=ct, minutes=60))


@extend_schema(tags=["portal-interviews"])
class AIRecordingSaveView(PortalInterviewMixin, APIView):
    @extend_schema(
        summary="Confirm the uploaded recording",
        request=s.RecordingSaveSerializer,
        responses=s.RecordingSerializer,
    )
    def post(self, request, pk: int):
        itv = self.get_mine(request, pk)
        ser = s.RecordingSaveSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            rec = ai_interview.save_recording(itv, **ser.validated_data)
        except ScheduleError as exc:
            raise schedule_error(exc) from exc
        return Response(s.RecordingSerializer(rec).data, status=201)
