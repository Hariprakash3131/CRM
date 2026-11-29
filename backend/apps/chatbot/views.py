"""Chatbot API: public web widget, WhatsApp webhook, staff handover queue (build guide Part D)."""

from __future__ import annotations

import hmac
import json
import logging
import secrets

from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.chatbot import serializers as s
from apps.chatbot import whatsapp
from apps.chatbot.models import ChatChannel, ChatMessage, ChatSession, ChatState, WhatsAppEvent
from apps.chatbot.services import bot
from apps.chatbot.tasks import process_whatsapp_event, send_replies
from apps.jobs.models import Job
from apps.jobs.public_views import public_company
from apps.jobs.services.applications import CvUpload
from apps.platform.services.audit import log_event
from common.authentication import CompanyJWTAuthentication
from common.exceptions import APIError
from common.hashing import hmac_hash
from common.statuses import JobStatus
from common.viewsets import BaseCompanyReadOnlyViewSet

log = logging.getLogger(__name__)
TOKEN_HEADER = OpenApiParameter(
    "X-Chat-Token", str, location=OpenApiParameter.HEADER, required=True
)


def _token_hash(token: str) -> str:
    return hmac_hash(token, purpose="chat_session")


class PublicChatMixin:
    authentication_classes = [CompanyJWTAuthentication]  # optional: signed-in candidate
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_chat"

    def web_session(self, request, pk) -> ChatSession:
        token = request.headers.get("X-Chat-Token", "")
        session = (
            ChatSession.objects.select_related("company", "job")
            .filter(pk=pk, channel=ChatChannel.WEB)
            .first()
        )
        if not (token and session and hmac.compare_digest(session.token_hash, _token_hash(token))):
            raise Http404
        return session


def _state(session, replies) -> dict:
    return {
        "id": session.pk,
        "language": session.language,
        "state": session.state,
        "current_slot": "" if session.current_slot.startswith("_") else session.current_slot,
        "replies": replies,
    }


class ChatStartView(PublicChatMixin, APIView):
    @extend_schema(
        tags=["chatbot"],
        summary="Start a web chat (career page / candidate portal)",
        request=s.StartChatSerializer,
        responses={201: s.StartChatResponseSerializer},
    )
    def post(self, request):
        data = s.StartChatSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        company = public_company(v["company"])
        job = None
        if v.get("job"):
            job = Job.objects.filter(company=company, slug=v["job"], status=JobStatus.OPEN).first()
            if job is None:
                raise APIError("job_closed", "This job is not open for applications.", 404)
        candidate = None
        user = request.user
        if getattr(user, "is_authenticated", False) and user.user_type == "candidate":
            if user.company_id == company.pk:
                candidate = getattr(user, "candidate_profile", None)
        session, turn = bot.start_session(
            company,
            channel=ChatChannel.WEB,
            language=v["language"],
            job=job,
            candidate=candidate,
            consent=v["consent_data_use"],
        )
        token = secrets.token_urlsafe(24)
        session.token_hash = _token_hash(token)
        session.save(update_fields=["token_hash", "updated_at"])
        return Response({**_state(session, turn.replies), "token": token}, status=201)


class ChatMessagesView(PublicChatMixin, APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(
        tags=["chatbot"],
        summary="Messages of this chat (poll with ?after=<id> for recruiter replies)",
        parameters=[TOKEN_HEADER, OpenApiParameter("after", int, required=False)],
        responses=s.ChatMessageSerializer(many=True),
    )
    def get(self, request, pk: int):
        session = self.web_session(request, pk)
        qs = session.messages.order_by("created_at", "id")
        after = request.query_params.get("after")
        if after and after.isdigit():
            qs = qs.filter(pk__gt=int(after))
        return Response(s.ChatMessageSerializer(qs[:100], many=True).data)

    @extend_schema(
        tags=["chatbot"],
        summary="Send a message or a CV; returns the bot's replies",
        parameters=[TOKEN_HEADER],
        request={
            "application/json": s.SendMessageSerializer,
            "multipart/form-data": s.SendMessageSerializer,
        },
        responses=s.ChatStateSerializer,
    )
    def post(self, request, pk: int):
        session = self.web_session(request, pk)
        data = s.SendMessageSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        f = data.validated_data.get("cv")
        cv = CvUpload(f.read(), f.name) if f else None
        turn = bot.handle_message(session, data.validated_data.get("text", ""), cv=cv)
        return Response(_state(turn.session, turn.replies))


class ChatLanguageView(PublicChatMixin, APIView):
    @extend_schema(
        tags=["chatbot"],
        summary="Switch the chat language (en / ta / hi)",
        parameters=[TOKEN_HEADER],
        request=s.LanguageSerializer,
        responses=s.ChatStateSerializer,
    )
    def post(self, request, pk: int):
        session = self.web_session(request, pk)
        data = s.LanguageSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        with transaction.atomic():
            session = ChatSession.objects.select_for_update().get(pk=session.pk)
            turn = bot.switch_language(session, data.validated_data["language"])
        return Response(_state(session, turn.replies))


class WhatsAppWebhookView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["chatbot"],
        summary="Meta webhook verification (hub.challenge)",
        parameters=[
            OpenApiParameter("hub.mode", str),
            OpenApiParameter("hub.verify_token", str),
            OpenApiParameter("hub.challenge", str),
        ],
        responses={(200, "text/plain"): OpenApiTypes.STR},
    )
    def get(self, request):
        p = request.query_params
        expected = whatsapp.settings.WHATSAPP_VERIFY_TOKEN
        given = p.get("hub.verify_token", "")
        if p.get("hub.mode") == "subscribe" and expected and hmac.compare_digest(expected, given):
            return HttpResponse(p.get("hub.challenge", ""), content_type="text/plain")
        raise APIError("verify_failed", "Verification failed.", 403)

    @extend_schema(
        tags=["chatbot"],
        summary="Inbound WhatsApp messages (X-Hub-Signature-256 checked)",
        request=OpenApiTypes.OBJECT,
        responses={200: None},
    )
    def post(self, request):
        raw = request.body
        ok = whatsapp.signature_ok(raw, request.headers.get("X-Hub-Signature-256", ""))
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError as exc:
            raise APIError("bad_payload", "Invalid JSON.") from exc
        companies = {whatsapp.company_for(p)[0] for p in whatsapp.phone_number_ids(payload)}
        companies.discard(None)
        events = [
            WhatsAppEvent.objects.create(company=c, raw=payload, signature_ok=ok) for c in companies
        ]
        if not ok:
            log.warning("WhatsApp webhook with a bad signature (stored %s events)", len(events))
            raise APIError("signature_invalid", "Invalid signature.", 401)
        for event in events:
            transaction.on_commit(lambda pk=event.pk: process_whatsapp_event.delay(pk))
        return Response(status=status.HTTP_200_OK)


@extend_schema(
    tags=["chatbot"],
    parameters=[OpenApiParameter("state", str, required=False, description="Default handed_over")],
)
class HandoverViewSet(BaseCompanyReadOnlyViewSet):
    """Chats the bot handed to a person. Take one, reply (web or WhatsApp), give back to bot."""

    queryset = ChatSession.objects.select_related("job", "candidate", "handed_over_to").order_by(
        "-last_message_at", "-id"
    )
    module = "candidates"
    action_permissions = {"take": "update", "reply": "update", "release": "update"}
    scope_distinct = True

    def own_q(self, user):
        return Q(handed_over_to=user) | Q(application__owner=user) | Q(job__owner=user)

    def get_serializer_class(self):
        return s.HandoverDetailSerializer if self.action == "retrieve" else s.HandoverSerializer

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.action == "list":
            qs = qs.filter(state=self.request.query_params.get("state") or ChatState.HANDED_OVER)
        return qs

    def _audit(self, session, what: str):
        log_event(
            company=self.request.company,
            actor=self.request.user,
            action=f"chat.{what}",
            obj=session,
            request=self.request,
        )

    @extend_schema(summary="Take this chat", request=None, responses=s.HandoverSerializer)
    @action(detail=True, methods=["post"])
    def take(self, request, pk=None):
        session = self.get_object()
        session.handed_over_to = request.user
        session.state = ChatState.HANDED_OVER
        session.handed_over_at = session.handed_over_at or timezone.now()
        session.save()
        self._audit(session, "take")
        return Response(s.HandoverSerializer(session).data)

    @extend_schema(
        summary="Reply as a recruiter",
        request=s.RecruiterReplySerializer,
        responses=s.ChatMessageSerializer,
    )
    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        session = self.get_object()
        data = s.RecruiterReplySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if session.state != ChatState.HANDED_OVER:
            raise APIError("not_handed_over", "Take the chat before replying.", 409)
        msg = ChatMessage.objects.create(
            company=request.company,
            session=session,
            direction=ChatMessage.Direction.OUT,
            text=data.validated_data["text"],
        )
        if session.handed_over_to_id is None:
            session.handed_over_to = request.user
        session.last_message_at = timezone.now()
        session.save()
        if session.channel == ChatChannel.WHATSAPP:
            send_replies(session, [msg.text])
        return Response(s.ChatMessageSerializer(msg).data, status=201)

    @extend_schema(
        summary="Give the chat back to the bot", request=None, responses=s.HandoverSerializer
    )
    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        session = self.get_object()
        session.state = ChatState.COMPLETED if session.application_id else ChatState.ACTIVE
        session.save(update_fields=["state", "updated_at"])
        self._audit(session, "release")
        return Response(s.HandoverSerializer(session).data)
