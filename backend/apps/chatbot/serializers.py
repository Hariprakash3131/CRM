from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from apps.chatbot.models import ChatMessage, ChatSession
from apps.chatbot.texts import LANGUAGES

LANGUAGE_CHOICES = [("en", "English"), ("ta", "Tamil"), ("hi", "Hindi")]
assert {c for c, _ in LANGUAGE_CHOICES} == set(LANGUAGES)


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "direction", "text", "created_at"]
        read_only_fields = fields


class StartChatSerializer(serializers.Serializer):
    company = serializers.SlugField(help_text="Company slug (from the career page URL)")
    job = serializers.SlugField(required=False, allow_blank=True, help_text="Job slug, if any")
    language = serializers.ChoiceField(choices=LANGUAGE_CHOICES, default="en")
    consent_data_use = serializers.BooleanField(
        default=False, help_text="Ticked in the widget; otherwise the bot asks for YES"
    )


class ChatStateSerializer(serializers.ModelSerializer):
    replies = serializers.ListField(child=serializers.CharField(), read_only=True)

    class Meta:
        model = ChatSession
        fields = ["id", "language", "state", "current_slot", "replies"]
        read_only_fields = fields


class StartChatResponseSerializer(ChatStateSerializer):
    token = serializers.CharField(read_only=True, help_text="Send as X-Chat-Token header")

    class Meta(ChatStateSerializer.Meta):
        fields = ChatStateSerializer.Meta.fields + ["token"]
        read_only_fields = fields


class SendMessageSerializer(serializers.Serializer):
    text = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    cv = serializers.FileField(required=False, help_text="PDF or Word CV, up to 5 MB")

    def validate(self, attrs):
        if not attrs.get("text", "").strip() and not attrs.get("cv"):
            raise serializers.ValidationError("Send a message or a CV.")
        f = attrs.get("cv")
        if f and f.size > settings.CV_MAX_BYTES:
            raise serializers.ValidationError({"cv": "The CV must be 5 MB or smaller."})
        return attrs


class LanguageSerializer(serializers.Serializer):
    language = serializers.ChoiceField(choices=LANGUAGE_CHOICES)


class HandoverSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    job_title = serializers.CharField(source="job.title", default=None, read_only=True)
    handed_over_to_name = serializers.CharField(
        source="handed_over_to.full_name", default=None, read_only=True
    )
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = ChatSession
        fields = [
            "id",
            "channel",
            "language",
            "state",
            "name",
            "candidate",
            "application",
            "job",
            "job_title",
            "handed_over_to",
            "handed_over_to_name",
            "handed_over_at",
            "last_message_at",
            "last_message",
        ]
        read_only_fields = fields

    def get_name(self, s) -> str:
        return (s.slots or {}).get("_name") or (s.candidate.full_name if s.candidate else "")

    def get_last_message(self, s) -> str:
        last = s.messages.order_by("-created_at", "-id").first()
        return last.text[:200] if last else ""


class HandoverDetailSerializer(HandoverSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)
    answers = serializers.SerializerMethodField()

    class Meta(HandoverSerializer.Meta):
        fields = HandoverSerializer.Meta.fields + ["answers", "messages"]
        read_only_fields = fields

    def get_answers(self, s) -> dict:
        return {k: v for k, v in (s.slots or {}).items() if not k.startswith("_")}


class RecruiterReplySerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2000)
