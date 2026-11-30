from __future__ import annotations

from rest_framework import serializers

from apps.assessments import judge0
from apps.assessments.models import (
    Assessment,
    AssessmentAttempt,
    CodeIntegrityEvent,
    CodingProblem,
    PlagiarismMatch,
    TaskKind,
    TestCase,
)
from apps.interviews.models import PassFail
from apps.jobs.models import Application
from common.serializers import CompanyPKField


class AssessmentSerializer(serializers.ModelSerializer):
    task_count = serializers.IntegerField(source="problems.count", read_only=True)

    class Meta:
        model = Assessment
        fields = [
            "id",
            "role",
            "title",
            "description",
            "duration_min",
            "pass_percent",
            "is_active",
            "task_count",
            "created_at",
        ]
        read_only_fields = ["id", "task_count", "created_at"]

    def validate_pass_percent(self, v):
        if not 0 <= v <= 100:
            raise serializers.ValidationError("Between 0 and 100.")
        return v


class TestCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestCase
        fields = ["id", "input", "expected_output", "is_hidden", "weight", "order"]
        read_only_fields = ["id"]


class CodingProblemSerializer(serializers.ModelSerializer):
    assessment = CompanyPKField(queryset=Assessment.objects.all())
    test_cases = TestCaseSerializer(many=True, required=False)

    class Meta:
        model = CodingProblem
        fields = [
            "id",
            "assessment",
            "kind",
            "title",
            "statement",
            "starter_code",
            "allowed_languages",
            "order",
            "weight",
            "max_score",
            "time_limit_s",
            "memory_limit_kb",
            "rubric",
            "test_cases",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_allowed_languages(self, value):
        unknown = [v for v in value if v not in judge0.LANGUAGES]
        if unknown:
            raise serializers.ValidationError(f"Unknown Judge0 language ids: {unknown}")
        return value

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", TaskKind.CODING))
        cases = attrs.get("test_cases")
        if kind in (TaskKind.CODING, TaskKind.DEBUGGING):
            if cases is not None and not cases:
                raise serializers.ValidationError({"test_cases": "Add at least one test case."})
            if cases is not None and not any(c.get("is_hidden") for c in cases):
                raise serializers.ValidationError(
                    {"test_cases": "Add at least one hidden test case."}
                )
        elif not attrs.get("rubric", getattr(self.instance, "rubric", [])):
            raise serializers.ValidationError({"rubric": "List what a good answer covers."})
        return attrs

    def _save_cases(self, problem, cases):
        if cases is None:
            return
        problem.test_cases.all().delete()
        TestCase.objects.bulk_create(
            TestCase(company_id=problem.company_id, problem=problem, **c) for c in cases
        )

    def create(self, validated):
        cases = validated.pop("test_cases", None)
        problem = super().create(validated)
        self._save_cases(problem, cases)
        return problem

    def update(self, instance, validated):
        cases = validated.pop("test_cases", None)
        problem = super().update(instance, validated)
        self._save_cases(problem, cases)
        return problem


class AssignSerializer(serializers.Serializer):
    application = CompanyPKField(queryset=Application.objects.all())
    assessment = CompanyPKField(queryset=Assessment.objects.all())


class AttemptSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="assessment.title", read_only=True)
    candidate = serializers.IntegerField(source="application.candidate_id", read_only=True)
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    percent = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = AssessmentAttempt
        fields = [
            "id",
            "application",
            "assessment",
            "title",
            "candidate",
            "candidate_name",
            "status",
            "started_at",
            "deadline_at",
            "submitted_at",
            "percent",
            "passed",
            "review_status",
            "review_reason",
        ]
        read_only_fields = fields


class Round2ReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=PassFail.choices)
    reason = serializers.CharField()


class RunSerializer(serializers.Serializer):
    attempt = serializers.IntegerField()
    problem = serializers.IntegerField()
    language_id = serializers.IntegerField()
    code = serializers.CharField(max_length=65536, trim_whitespace=False)
    stdin = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        max_length=10000,
        help_text="Optional custom input",
    )


class SubmitSerializer(serializers.Serializer):
    attempt = serializers.IntegerField()
    problem = serializers.IntegerField()
    language_id = serializers.IntegerField(required=False, default=0)
    code = serializers.CharField(
        max_length=65536,
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        help_text="Code, or the written answer",
    )
    file_path = serializers.CharField(
        required=False, allow_blank=True, help_text="Project task: path from upload-url"
    )


class EventSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=CodeIntegrityEvent.Kind.choices)
    occurred_at = serializers.DateTimeField(required=False)
    detail = serializers.DictField(
        required=False, default=dict, help_text='e.g. {"chars": 420, "problem": 3}'
    )


class UploadSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(
        choices=[("application/zip", "zip"), ("application/pdf", "pdf"), ("text/plain", "txt")]
    )


class PlagiarismSerializer(serializers.ModelSerializer):
    other_candidate = serializers.IntegerField(
        source="other_submission.attempt.application.candidate_id", read_only=True
    )
    other_code = serializers.CharField(source="other_submission.code", read_only=True)

    class Meta:
        model = PlagiarismMatch
        fields = [
            "id",
            "submission",
            "other_submission",
            "other_candidate",
            "similarity",
            "flagged",
            "other_code",
        ]
        read_only_fields = fields
