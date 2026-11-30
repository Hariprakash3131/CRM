from __future__ import annotations

from datetime import time, timedelta

from rest_framework import serializers

from apps.interviews.models import (
    Interview,
    InterviewerAvailability,
    InterviewKind,
    InterviewRound,
    InterviewSlot,
    Recording,
    Scorecard,
)
from apps.jobs.models import Application, Job
from apps.platform.models import User
from common.serializers import CompanyPKField

RECORDING_TYPES = ("video/webm", "video/mp4", "audio/webm", "audio/mpeg")


class AvailabilitySerializer(serializers.ModelSerializer):
    interviewer = CompanyPKField(queryset=User.objects.filter(user_type="staff"), required=False)

    class Meta:
        model = InterviewerAvailability
        fields = ["id", "interviewer", "start_at", "end_at", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        start = attrs.get("start_at", getattr(self.instance, "start_at", None))
        end = attrs.get("end_at", getattr(self.instance, "end_at", None))
        if start and end and (end <= start or end - start > timedelta(hours=14)):
            raise serializers.ValidationError(
                {"end_at": "End must be after the start, within 14 hours."}
            )
        return attrs


class SlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = InterviewSlot
        fields = ["id", "round", "interviewer", "job", "start_at", "end_at", "is_booked"]
        read_only_fields = fields


class GenerateSlotsSerializer(serializers.Serializer):
    round = serializers.ChoiceField(choices=InterviewRound.choices)
    job = CompanyPKField(queryset=Job.objects.all(), required=False, allow_null=True)
    interviewer = CompanyPKField(
        queryset=User.objects.filter(user_type="staff"), required=False, allow_null=True
    )
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    day_start = serializers.TimeField(default=time(10, 0))
    day_end = serializers.TimeField(default=time(17, 0))
    duration_min = serializers.IntegerField(default=30, min_value=15, max_value=120)
    gap_min = serializers.IntegerField(default=0, min_value=0, max_value=60)
    parallel = serializers.IntegerField(
        default=1, min_value=1, max_value=20, help_text="AI rounds: candidates at the same time"
    )
    weekdays_only = serializers.BooleanField(default=True)


class InterviewSerializer(serializers.ModelSerializer):
    application = CompanyPKField(queryset=Application.objects.all())
    interviewer = CompanyPKField(
        queryset=User.objects.filter(user_type="staff"), required=False, allow_null=True
    )
    candidate = serializers.IntegerField(source="application.candidate_id", read_only=True)
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    job_title = serializers.CharField(source="application.job.title", read_only=True)
    score = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = Interview
        fields = [
            "id",
            "application",
            "candidate",
            "candidate_name",
            "job_title",
            "round",
            "kind",
            "status",
            "slot",
            "scheduled_at",
            "duration_min",
            "interviewer",
            "meeting_link",
            "reschedule_count",
            "no_show_count",
            "started_at",
            "ended_at",
            "result",
            "score",
            "calendar_provider",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "slot",
            "scheduled_at",
            "reschedule_count",
            "no_show_count",
            "started_at",
            "ended_at",
            "result",
            "score",
            "calendar_provider",
            "created_at",
            "meeting_link",
        ]

    def validate(self, attrs):
        if attrs.get("round") == InterviewRound.ROUND1 and attrs.get("kind") == InterviewKind.AI:
            raise serializers.ValidationError(
                "Round 1 AI interviews are created automatically after the aptitude test."
            )
        if attrs.get("kind") == InterviewKind.HUMAN and not attrs.get("interviewer"):
            raise serializers.ValidationError({"interviewer": "Choose the interviewer."})
        return attrs


class StaffRescheduleSerializer(serializers.Serializer):
    slot = serializers.IntegerField()
    reason = serializers.CharField()


class SlotPickSerializer(serializers.Serializer):
    slot = serializers.IntegerField()


class ScorecardSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scorecard
        fields = [
            "technical",
            "problem_solving",
            "practical",
            "communication",
            "confidence",
            "weights",
            "total",
            "result",
            "summary",
            "evidence",
            "created_at",
        ]
        read_only_fields = fields


class RecordingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recording
        fields = [
            "id",
            "interview",
            "duration_s",
            "size_bytes",
            "delete_after",
            "deleted_at",
            "created_at",
        ]
        read_only_fields = fields


class StartSerializer(serializers.Serializer):
    recording_consent = serializers.BooleanField(
        help_text="The candidate clicked 'I agree' to recording (brief §6.3)"
    )


class AIAnswerSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    transcript = serializers.CharField(
        allow_blank=True, max_length=20000, help_text="Speech-to-text of the answer"
    )
    duration_s = serializers.IntegerField(default=0, min_value=0)


class RecordingUrlSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(choices=[(c, c) for c in RECORDING_TYPES])


class RecordingSaveSerializer(serializers.Serializer):
    path = serializers.CharField()
    duration_s = serializers.IntegerField(min_value=0)
    size_bytes = serializers.IntegerField(min_value=0)


class AIStateSerializer(serializers.Serializer):
    interview_id = serializers.IntegerField()
    status = serializers.CharField()
    duration_min = serializers.IntegerField()
    seconds_left = serializers.IntegerField(allow_null=True)
    answered = serializers.IntegerField()
    total = serializers.IntegerField()
    recording_allowed = serializers.BooleanField()
    question = serializers.DictField(allow_null=True)
    result = serializers.CharField(allow_null=True)


class SpeechTokenSerializer(serializers.Serializer):
    token = serializers.CharField()
    region = serializers.CharField()
    expires_in = serializers.IntegerField()
