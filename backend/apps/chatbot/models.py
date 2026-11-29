"""Chatbot tables (build guide Part C · Chatbot). Web widget and WhatsApp share the same bot."""

from django.db import models

from common.fields import EncryptedTextField
from common.models import CompanyScopedModel


class ChatChannel(models.TextChoices):
    WEB = "web", "Website / portal"
    WHATSAPP = "whatsapp", "WhatsApp"


class ChatState(models.TextChoices):
    ACTIVE = "active", "Active"
    COMPLETED = "completed", "Completed"
    HANDED_OVER = "handed_over", "Handed over to recruiter"
    CLOSED = "closed", "Closed"


class ChatSession(CompanyScopedModel):
    channel = models.CharField(max_length=10, choices=ChatChannel.choices)
    candidate = models.ForeignKey(
        "candidates.Candidate",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="chat_sessions",
    )
    application = models.ForeignKey(
        "jobs.Application", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    job = models.ForeignKey(
        "jobs.Job",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The job the candidate is applying for in this chat",
    )
    token_hash = models.CharField(
        max_length=64, blank=True, help_text="Web widget: hash of the session token"
    )
    wa_id = EncryptedTextField(blank=True, default="", help_text="WhatsApp number (E.164)")
    wa_id_hash = models.CharField(
        max_length=64, blank=True, db_index=True, help_text="Hash of the WhatsApp number"
    )
    language = models.CharField(max_length=2, default="en", help_text="en / ta / hi")
    state = models.CharField(max_length=12, choices=ChatState.choices, default=ChatState.ACTIVE)
    current_slot = models.CharField(max_length=40, blank=True)
    slots = models.JSONField(default=dict, blank=True, help_text="Collected answers")
    handed_over_to = models.ForeignKey(
        "platform.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handed_over_at = models.DateTimeField(null=True, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "chat_sessions"
        ordering = ["-last_message_at"]
        indexes = [models.Index(fields=["company", "state"], name="ix_chat_company_state")]


class ChatMessage(CompanyScopedModel):
    class Direction(models.TextChoices):
        IN = "in", "From candidate"
        OUT = "out", "From bot / recruiter"

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    direction = models.CharField(max_length=3, choices=Direction.choices)
    text = models.TextField()
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    confidence = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True)
    provider_message_id = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "chat_messages"
        ordering = ["created_at", "id"]


class WhatsAppEvent(CompanyScopedModel):
    raw = models.JSONField()
    signature_ok = models.BooleanField()
    processed = models.BooleanField(default=False)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "whatsapp_events"
        ordering = ["-created_at"]
