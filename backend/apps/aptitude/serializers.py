from __future__ import annotations

from rest_framework import serializers

from apps.aptitude.models import (
    AptitudeTest,
    Difficulty,
    Question,
    QuestionKind,
    ReviewStatus,
    TestAttempt,
)
from apps.jobs.models import Job
from common.serializers import CompanyPKField
from common.statuses import ViolationKind

UPLOAD_KINDS = [("clip", "10-second clip"), ("screenshot", "Screenshot"), ("id_photo", "ID photo")]
UPLOAD_TYPES = {
    "clip": ("video/webm", "video/mp4"),
    "screenshot": ("image/jpeg", "image/png", "image/webp"),
    "id_photo": ("image/jpeg", "image/png", "image/webp"),
}
REVIEW_DECISIONS = [
    (ReviewStatus.VALID.value, "Valid"),
    (ReviewStatus.MALPRACTICE.value, "Malpractice"),
]


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = [
            "id",
            "topic",
            "difficulty",
            "kind",
            "text",
            "options",
            "answer",
            "marks",
            "explanation",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", QuestionKind.MCQ_SINGLE))
        options = attrs.get("options", getattr(self.instance, "options", []))
        answer = attrs.get("answer", getattr(self.instance, "answer", None))
        if kind == QuestionKind.NUMERIC:
            value = answer.get("value") if isinstance(answer, dict) else answer
            if not isinstance(value, (int, float)):
                raise serializers.ValidationError({"answer": "Give the numeric answer."})
            return attrs
        if not isinstance(options, list) or len(options) < 2:
            raise serializers.ValidationError({"options": "Give at least two options."})
        if not (
            isinstance(answer, list)
            and answer
            and all(isinstance(i, int) and 0 <= i < len(options) for i in answer)
        ):
            raise serializers.ValidationError({"answer": "List the correct option indexes."})
        if kind == QuestionKind.MCQ_SINGLE and len(answer) != 1:
            raise serializers.ValidationError({"answer": "Exactly one correct option."})
        return attrs


class QuestionImportSerializer(serializers.Serializer):
    file = serializers.FileField(
        help_text="CSV: topic,difficulty,kind,text,options (A|B|C),answer (B or A|C or 42~0.5),"
        "marks,explanation"
    )


class ImportResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    errors = serializers.ListField(child=serializers.DictField())


class AptitudeTestSerializer(serializers.ModelSerializer):
    job = CompanyPKField(queryset=Job.objects.all(), required=False, allow_null=True)
    question_count = serializers.SerializerMethodField()

    class Meta:
        model = AptitudeTest
        fields = [
            "id",
            "name",
            "job",
            "duration_min",
            "counts_by_difficulty",
            "topics",
            "pass_percent",
            "validity_hours",
            "is_active",
            "question_count",
            "created_at",
        ]
        read_only_fields = ["id", "question_count", "created_at"]

    def get_question_count(self, t) -> int:
        return sum(int(v) for v in (t.counts_by_difficulty or {}).values())

    def validate_counts_by_difficulty(self, counts):
        if not isinstance(counts, dict) or not counts or set(counts) - set(Difficulty.values):
            raise serializers.ValidationError('Use {"easy": 4, "medium": 4, "hard": 2}.')
        if any(not isinstance(v, int) or v < 0 for v in counts.values()) or not sum(
            counts.values()
        ):
            raise serializers.ValidationError(
                "Counts must be whole numbers, at least one question."
            )
        return counts

    def validate_pass_percent(self, v):
        if not 0 <= v <= 100:
            raise serializers.ValidationError("Between 0 and 100.")
        return v

    def validate_duration_min(self, v):
        if not 5 <= v <= 240:
            raise serializers.ValidationError("Between 5 and 240 minutes.")
        return v


class InviteSerializer(serializers.Serializer):
    applications = serializers.ListField(
        child=serializers.IntegerField(), min_length=1, max_length=200
    )


class InviteResultSerializer(serializers.Serializer):
    application = serializers.IntegerField()
    invite = serializers.IntegerField(allow_null=True)
    expires_at = serializers.DateTimeField(allow_null=True)
    error = serializers.CharField(allow_null=True)


class AttemptListSerializer(serializers.ModelSerializer):
    test = serializers.CharField(source="invite.test.name")
    application = serializers.IntegerField(source="invite.application_id")
    candidate = serializers.IntegerField(source="invite.application.candidate_id")
    candidate_name = serializers.CharField(source="invite.application.candidate.full_name")
    percent = serializers.FloatField(allow_null=True)

    class Meta:
        model = TestAttempt
        fields = [
            "id",
            "test",
            "application",
            "candidate",
            "candidate_name",
            "status",
            "percent",
            "integrity_score",
            "strikes",
            "review_status",
            "passed",
            "started_at",
            "submitted_at",
        ]
        read_only_fields = fields


class ReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=REVIEW_DECISIONS)
    reason = serializers.CharField(help_text="Required (rule 4); saved in the audit log")
    resume = serializers.BooleanField(
        default=False, help_text="Valid + frozen only: let the candidate finish the time left"
    )


class ClipViewSerializer(serializers.Serializer):
    violation = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=[("clip", "Clip"), ("screenshot", "Screenshot")])


# ------------------------------------------------------------------ portal (candidate)


class PrecheckSerializer(serializers.Serializer):
    camera = serializers.BooleanField()
    microphone = serializers.BooleanField()
    screen_share = serializers.BooleanField(help_text="Whole screen shared (not a tab)")
    fullscreen = serializers.BooleanField()
    id_photo_path = serializers.CharField(
        required=False, allow_blank=True, help_text="Path returned by clip-url (id_photo)"
    )
    id_match_score = serializers.FloatField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=1,
        help_text="Face match from the browser (MediaPipe); recruiters see the photo in review",
    )


class TestConsentSerializer(serializers.Serializer):
    rules_accepted = serializers.BooleanField()
    recording = serializers.BooleanField()


class AnswerSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    answer = serializers.JSONField(
        allow_null=True, help_text="Displayed option index (or list) for MCQ, number for numeric"
    )
    time_ms = serializers.IntegerField(required=False, default=0, min_value=0)


class ViolationReportSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ViolationKind.choices)
    occurred_at = serializers.DateTimeField(required=False)
    detail = serializers.DictField(required=False, default=dict)


class ViolationResultSerializer(serializers.Serializer):
    violation = serializers.IntegerField()
    action = serializers.ChoiceField(choices=["warning", "final_warning", "frozen", "terminated"])
    strikes = serializers.IntegerField()
    status = serializers.CharField()


class UploadUrlSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=UPLOAD_KINDS)
    violation = serializers.IntegerField(required=False, help_text="For clip / screenshot")
    content_type = serializers.CharField()

    def validate(self, attrs):
        if attrs["content_type"] not in UPLOAD_TYPES[attrs["kind"]]:
            raise serializers.ValidationError(
                {"content_type": f"Use one of {', '.join(UPLOAD_TYPES[attrs['kind']])}."}
            )
        if attrs["kind"] != "id_photo" and not attrs.get("violation"):
            raise serializers.ValidationError({"violation": "Which violation is this for?"})
        return attrs


class UploadUrlResultSerializer(serializers.Serializer):
    url = serializers.CharField()
    method = serializers.CharField()
    headers = serializers.DictField()
    path = serializers.CharField()
    expires_in = serializers.IntegerField()


class PortalTestSerializer(serializers.Serializer):
    attempt_id = serializers.IntegerField()
    test = serializers.CharField()
    duration_min = serializers.IntegerField()
    question_count = serializers.IntegerField()
    status = serializers.CharField()
    expires_at = serializers.DateTimeField()
    precheck_passed = serializers.BooleanField()
    precheck_problems = serializers.ListField(child=serializers.CharField())
    consent_given = serializers.BooleanField()
    rules = serializers.ListField(child=serializers.CharField())
    deadline_at = serializers.DateTimeField(allow_null=True)
    seconds_left = serializers.IntegerField(allow_null=True)
    questions = serializers.ListField(child=serializers.DictField())
