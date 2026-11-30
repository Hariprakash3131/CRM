"""M3 serializers. Blind mode (brief §6.1): name, photo, gender, age (date of birth), college —
and contact details, which would reveal the name — are hidden until the candidate has been
Shortlisted. The view decides which candidates are hidden and passes `hidden_ids` in context."""

from __future__ import annotations

from rest_framework import serializers

from apps.candidates.models import (
    Candidate,
    CandidateEducation,
    CandidateExperience,
    CandidateFile,
    CandidateProject,
    CandidateSkill,
    CvFlag,
    DataRequest,
    ScreeningResult,
    TalentPoolEntry,
    TimelineEvent,
)
from apps.jobs.models import Application
from common.hashing import email_hash, normalize_phone
from common.serializers import CompanyPKField
from common.statuses import ScreeningDecision

BLIND_FIELDS = ("email", "phone", "photo_path", "gender", "date_of_birth")
MANUAL_STATUSES = ("rejected", "on_hold", "withdrawn")
CV_FLAG_REVIEW_STATUSES = [
    (CvFlag.Status.CONFIRMED.value, CvFlag.Status.CONFIRMED.label),
    (CvFlag.Status.DISMISSED.value, CvFlag.Status.DISMISSED.label),
]


def blind_label(candidate_id: int) -> str:
    return f"Candidate #{candidate_id}"


class BlindMixin:
    """Masks identity fields for candidates listed in context["hidden_ids"]."""

    def is_hidden(self, candidate_id: int) -> bool:
        return candidate_id in self.context.get("hidden_ids", set())

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.is_hidden(instance.pk):
            data["full_name"] = blind_label(instance.pk)
            for f in BLIND_FIELDS:
                if f in data:
                    data[f] = None
            for edu in data.get("education") or []:
                edu["institution"] = None
        data["blind"] = self.is_hidden(instance.pk)
        return data


class CandidateListSerializer(BlindMixin, serializers.ModelSerializer):
    source_code = serializers.CharField(source="source.code", read_only=True, default=None)
    skills = serializers.SerializerMethodField()
    blind = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Candidate
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "location",
            "current_title",
            "total_exp_months",
            "highest_qualification",
            "skills",
            "source_code",
            "owner",
            "blind",
            "created_at",
        ]
        read_only_fields = fields

    def get_skills(self, c) -> list[str]:
        return [s.name for s in c.skills.all()]


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateSkill
        fields = ["id", "name", "years", "source"]


class ExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateExperience
        fields = ["id", "company_name", "title", "start_date", "end_date", "is_current"]


class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateEducation
        fields = [
            "id",
            "degree",
            "field_of_study",
            "institution",
            "start_year",
            "end_year",
            "grade",
        ]


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateProject
        fields = ["id", "title", "description", "tech", "url"]


class FileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateFile
        fields = [
            "id",
            "kind",
            "original_name",
            "mime",
            "size_bytes",
            "parse_status",
            "ocr_used",
            "error",
            "created_at",
        ]


class ApplicationBriefSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title")
    score = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = ["id", "job", "job_title", "status", "applied_at", "duplicate_match", "score"]

    def get_score(self, app) -> float | None:
        latest = max(app.screening_results.all(), key=lambda r: (r.created_at, r.pk), default=None)
        return float(latest.score) if latest else None


class CandidateDetailSerializer(CandidateListSerializer):
    experience = ExperienceSerializer(many=True, read_only=True)
    education = EducationSerializer(many=True, read_only=True)
    projects = ProjectSerializer(many=True, read_only=True)
    skill_rows = SkillSerializer(source="skills", many=True, read_only=True)
    applications = ApplicationBriefSerializer(many=True, read_only=True)
    files = FileSerializer(many=True, read_only=True)
    in_talent_pool = serializers.SerializerMethodField()

    class Meta(CandidateListSerializer.Meta):
        fields = CandidateListSerializer.Meta.fields + [
            "gender",
            "date_of_birth",
            "photo_path",
            "current_company",
            "current_ctc",
            "expected_ctc",
            "notice_days",
            "availability",
            "skill_rows",
            "experience",
            "education",
            "projects",
            "applications",
            "files",
            "in_talent_pool",
            "updated_at",
        ]
        read_only_fields = fields

    def get_in_talent_pool(self, c) -> bool:
        return hasattr(c, "pool_entry")


class CandidateWriteSerializer(serializers.ModelSerializer):
    """Recruiter adds / edits a candidate by hand. Email is unique per company (email_hash)."""

    phone = serializers.CharField(required=False, allow_blank=True)
    current_ctc = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    expected_ctc = serializers.IntegerField(required=False, allow_null=True, min_value=0)

    class Meta:
        model = Candidate
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "location",
            "current_title",
            "current_company",
            "current_ctc",
            "expected_ctc",
            "notice_days",
            "availability",
            "highest_qualification",
        ]
        read_only_fields = ["id"]
        extra_kwargs = {"email": {"required": True, "allow_blank": False}}

    def validate_email(self, value):
        company = self.context["request"].company
        qs = Candidate.objects.filter(company=company, email_hash=email_hash(value))
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        existing = qs.first()
        if existing:
            raise serializers.ValidationError(
                f"A candidate with this email already exists (#{existing.pk})."
            )
        return value

    def validate_phone(self, value):
        try:
            return normalize_phone(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class TimelineSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default=None, read_only=True)

    class Meta:
        model = TimelineEvent
        fields = [
            "id",
            "kind",
            "title",
            "payload",
            "application",
            "actor",
            "actor_name",
            "created_at",
        ]
        read_only_fields = fields


class StatusChangeSerializer(serializers.Serializer):
    application = serializers.IntegerField()
    status = serializers.ChoiceField(choices=MANUAL_STATUSES)
    reason = serializers.CharField(help_text="Required: why (rule 4)")


class RescreenSerializer(serializers.Serializer):
    application = serializers.IntegerField()


class ScreeningResultSerializer(serializers.ModelSerializer):
    job = serializers.IntegerField(source="application.job_id", read_only=True)
    job_title = serializers.CharField(source="application.job.title", read_only=True)
    candidate = serializers.IntegerField(source="application.candidate_id", read_only=True)
    model = serializers.CharField(source="ai_result.model", default=None, read_only=True)
    prompt_version = serializers.CharField(
        source="ai_result.prompt_version", default=None, read_only=True
    )
    overridden_by_name = serializers.CharField(
        source="overridden_by.full_name", default=None, read_only=True
    )
    score = serializers.FloatField(read_only=True)

    class Meta:
        model = ScreeningResult
        fields = [
            "id",
            "application",
            "job",
            "job_title",
            "candidate",
            "score",
            "breakdown",
            "weights",
            "matched_skills",
            "missing_skills",
            "experience_gap_months",
            "reason",
            "evidence",
            "decision",
            "final_decision",
            "overridden_by",
            "overridden_by_name",
            "override_reason",
            "overridden_at",
            "ai_result",
            "model",
            "prompt_version",
            "created_at",
        ]
        read_only_fields = fields


class OverrideSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=ScreeningDecision.choices)
    reason = serializers.CharField(help_text="Required: written reason, saved in the audit log")


class CvFlagSerializer(serializers.ModelSerializer):
    candidate = CompanyPKField(queryset=Candidate.objects.all())
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.full_name", default=None, read_only=True
    )

    class Meta:
        model = CvFlag
        fields = [
            "id",
            "candidate",
            "file",
            "kind",
            "detail",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "review_reason",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "file",
            "status",
            "reviewed_by",
            "review_reason",
            "reviewed_at",
            "created_at",
        ]


class CvFlagReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=CV_FLAG_REVIEW_STATUSES)
    reason = serializers.CharField()


class TalentPoolSerializer(serializers.ModelSerializer):
    candidate = CompanyPKField(queryset=Candidate.objects.all())
    candidate_name = serializers.SerializerMethodField()
    tags = serializers.ListField(child=serializers.CharField(max_length=40), required=False)

    class Meta:
        model = TalentPoolEntry
        fields = ["id", "candidate", "candidate_name", "tags", "note", "added_by", "created_at"]
        read_only_fields = ["id", "added_by", "created_at"]

    def get_candidate_name(self, entry) -> str:
        if entry.candidate_id in self.context.get("hidden_ids", set()):
            return blind_label(entry.candidate_id)
        return entry.candidate.full_name


class CompareRowSerializer(serializers.Serializer):
    candidate = serializers.DictField()
    screening = serializers.DictField(allow_null=True)


class DataRequestSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="candidate.full_name", read_only=True)

    class Meta:

        model = DataRequest
        fields = [
            "id",
            "candidate",
            "candidate_name",
            "kind",
            "status",
            "reason",
            "handled_by",
            "handled_reason",
            "completed_at",
            "created_at",
        ]
        read_only_fields = fields


class DeletionRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class DecisionSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")
