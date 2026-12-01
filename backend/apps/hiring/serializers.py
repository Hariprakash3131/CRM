from __future__ import annotations

from rest_framework import serializers

from apps.hiring.models import (
    CandidateShare,
    Client,
    ClientFeedback,
    HireConfidenceReport,
    HRFeedback,
    JobRequest,
    Joining,
    Offer,
    OfferTemplate,
    OnboardingDocument,
)
from apps.interviews.models import Interview
from apps.jobs.models import Application
from common.serializers import CompanyPKField
from common.statuses import HRDecision

DOC_TYPES = ("application/pdf", "image/jpeg", "image/png")
CLIENT_DECISIONS = ClientFeedback.Decision.choices
JOINING_STATUSES = Joining.Status.choices
JOB_REQUEST_STATUSES = JobRequest.Status.choices


class ClientSerializer(serializers.ModelSerializer):
    contact_email = serializers.EmailField(required=False, allow_blank=True)

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "industry",
            "contact_name",
            "contact_email",
            "contact_phone",
            "owner",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "owner", "created_at"]


class ClientUserCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=200)


class ClientUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    is_active = serializers.BooleanField()


class ClientJobRequestSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)

    class Meta:
        model = JobRequest
        fields = [
            "id",
            "client",
            "client_name",
            "requested_by",
            "title",
            "description",
            "skills",
            "openings",
            "budget_min",
            "budget_max",
            "status",
            "job",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "client",
            "client_name",
            "requested_by",
            "status",
            "job",
            "created_at",
        ]

    def validate(self, attrs):
        lo, hi = attrs.get("budget_min"), attrs.get("budget_max")
        if lo and hi and lo > hi:
            raise serializers.ValidationError({"budget_max": "Must be at least the minimum."})
        return attrs


class ShareSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, default="")


class ShareResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateShare
        fields = ["id", "application", "client", "shared_by", "note", "created_at"]
        read_only_fields = fields


class ClientDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=CLIENT_DECISIONS)
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class ClientJobDecisionSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class HRFeedbackSerializer(serializers.ModelSerializer):
    application = CompanyPKField(queryset=Application.objects.all())
    interview = CompanyPKField(queryset=Interview.objects.all(), required=False, allow_null=True)
    decision = serializers.ChoiceField(choices=HRDecision.choices)
    reason = serializers.CharField(help_text="Required (brief §6.3), at least 10 characters")

    class Meta:
        model = HRFeedback
        fields = [
            "id",
            "application",
            "interview",
            "decision",
            "reason",
            "notes",
            "decided_by",
            "created_at",
        ]
        read_only_fields = ["id", "decided_by", "created_at"]


class HireConfidenceSerializer(serializers.ModelSerializer):
    recommendation = serializers.SerializerMethodField()
    strengths = serializers.SerializerMethodField()
    risks = serializers.SerializerMethodField()
    score = serializers.FloatField()

    class Meta:
        model = HireConfidenceReport
        fields = [
            "id",
            "application",
            "score",
            "recommendation",
            "summary",
            "strengths",
            "risks",
            "evidence",
            "ai_result",
            "created_at",
        ]
        read_only_fields = fields

    def _out(self, r) -> dict:
        return (r.ai_result.output if r.ai_result_id and r.ai_result.output else {}) or {}

    def get_recommendation(self, r) -> str:
        return self._out(r).get("recommendation", "")

    def get_strengths(self, r) -> list[str]:
        return self._out(r).get("strengths", [])

    def get_risks(self, r) -> list[str]:
        return self._out(r).get("risks", [])


class MeetingLinkSerializer(serializers.Serializer):
    url = serializers.URLField()

    def validate_url(self, url):
        from urllib.parse import urlparse

        host = urlparse(url).hostname or ""
        ok = url.startswith("https://") and (
            host.endswith("teams.microsoft.com") or host in ("meet.google.com", "teams.live.com")
        )
        if not ok:
            raise serializers.ValidationError("Use a Microsoft Teams or Google Meet link.")
        return url


class OfferTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OfferTemplate
        fields = ["id", "name", "body", "validity_days", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_validity_days(self, v):
        if not 1 <= v <= 30:
            raise serializers.ValidationError("Between 1 and 30 days.")
        return v

    def validate_body(self, body):
        from django.template import Engine, TemplateSyntaxError

        try:
            Engine(autoescape=True).from_string(body)
        except TemplateSyntaxError as exc:
            raise serializers.ValidationError(f"Template error: {exc}") from exc
        return body


class OfferSerializer(serializers.ModelSerializer):
    application = CompanyPKField(queryset=Application.objects.all())
    template = CompanyPKField(queryset=OfferTemplate.objects.all(), required=False, allow_null=True)
    ctc = serializers.IntegerField(min_value=1, help_text="Rupees per year")
    breakup = serializers.DictField(
        child=serializers.IntegerField(min_value=0),
        required=False,
        allow_null=True,
        help_text='{"Basic": 400000, ...}',
    )
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)

    class Meta:
        model = Offer
        fields = [
            "id",
            "application",
            "candidate_name",
            "template",
            "designation",
            "ctc",
            "breakup",
            "joining_date",
            "location",
            "probation_months",
            "terms",
            "status",
            "created_by",
            "approved_by",
            "approved_at",
            "sent_at",
            "valid_until",
            "reminder_sent_at",
            "accepted_at",
            "accepted_ip",
            "declined_at",
            "decline_reason",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "created_by",
            "approved_by",
            "approved_at",
            "sent_at",
            "valid_until",
            "reminder_sent_at",
            "accepted_at",
            "accepted_ip",
            "declined_at",
            "decline_reason",
            "created_at",
        ]

    def validate(self, attrs):
        ctc = attrs.get("ctc", getattr(self.instance, "ctc", None))
        breakup = attrs.get("breakup")
        if breakup and ctc and sum(breakup.values()) != ctc:
            raise serializers.ValidationError({"breakup": "The breakup must add up to the CTC."})
        return attrs


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField()


class OfferPortalSerializer(serializers.ModelSerializer):
    """What the candidate sees (their own offer)."""

    job_title = serializers.CharField(source="application.job.title", read_only=True)
    company = serializers.CharField(source="application.job.company.name", read_only=True)
    ctc = serializers.IntegerField(read_only=True)
    # an encrypted JSON field: declare it, or DRF sends the decrypted text instead of an object
    breakup = serializers.DictField(
        child=serializers.IntegerField(), read_only=True, allow_null=True
    )

    class Meta:
        model = Offer
        fields = [
            "id",
            "company",
            "job_title",
            "designation",
            "ctc",
            "breakup",
            "joining_date",
            "location",
            "probation_months",
            "terms",
            "status",
            "sent_at",
            "valid_until",
            "accepted_at",
            "declined_at",
        ]
        read_only_fields = fields


class OfferClientSerializer(serializers.ModelSerializer):
    """Client portal: no salary."""

    candidate_name = serializers.CharField(source="application.candidate.full_name")
    job_title = serializers.CharField(source="application.job.title")

    class Meta:
        model = Offer
        fields = [
            "id",
            "candidate_name",
            "job_title",
            "designation",
            "joining_date",
            "status",
            "sent_at",
            "accepted_at",
        ]
        read_only_fields = fields


class AcceptSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^\d{6}$", help_text="6-digit code from the email")


class DocumentSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = OnboardingDocument
        fields = [
            "id",
            "application",
            "kind",
            "label",
            "original_name",
            "status",
            "reject_reason",
            "verified_by",
            "verified_at",
            "uploaded_at",
        ]
        read_only_fields = fields


class VerifySerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=[("verified", "Verified"), ("rejected", "Rejected")])
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class DocUploadUrlSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(choices=[(c, c) for c in DOC_TYPES])


class DocConfirmSerializer(serializers.Serializer):
    document = serializers.IntegerField()
    path = serializers.CharField()
    original_name = serializers.CharField(max_length=255)


class JoiningSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)

    class Meta:
        model = Joining
        fields = [
            "id",
            "application",
            "candidate_name",
            "joining_date",
            "status",
            "joined_on",
            "reason",
            "updated_at",
        ]
        read_only_fields = fields


class JoiningUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Joining.Status.choices)
    joining_date = serializers.DateField(required=False)
    joined_on = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
