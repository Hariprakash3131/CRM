"""M2 serializers. Public serializers list their fields explicitly: nothing private by default."""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from apps.hiring.models import Client
from apps.jobs.models import (
    Application,
    BulkUpload,
    BulkUploadItem,
    HiringCost,
    Job,
    JobFeed,
    JobRound,
    RoundType,
    Source,
)
from apps.platform.models import Team
from common.serializers import CompanyPKField
from common.statuses import JobCloseReason

WEIGHT_KEYS = {"skills", "experience", "projects", "qualification", "other"}


class JobRoundSerializer(serializers.ModelSerializer):
    pass_mark = serializers.IntegerField(
        min_value=0, max_value=100, required=False, allow_null=True
    )

    class Meta:
        model = JobRound
        fields = ["id", "round_type", "order", "pass_mark", "config"]
        read_only_fields = ["id"]


def _clean_rounds(rounds: list[dict]) -> list[dict]:
    orders = [r["order"] for r in rounds]
    if len(orders) != len(set(orders)):
        raise serializers.ValidationError("Each round needs its own order number.")
    types = [r["round_type"] for r in rounds]
    if len(types) != len(set(types)):
        raise serializers.ValidationError("Each round type can be used once per job.")
    return sorted(rounds, key=lambda r: r["order"])


class JobRoundsSerializer(serializers.Serializer):
    rounds = JobRoundSerializer(many=True)

    def validate_rounds(self, rounds):
        return _clean_rounds(rounds)


class JobSkillSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    required = serializers.BooleanField(default=True)


class JobSerializer(serializers.ModelSerializer):
    skills = JobSkillSerializer(many=True, required=False)
    rounds = JobRoundSerializer(many=True, required=False)
    team = CompanyPKField(queryset=Team.objects.all(), required=False, allow_null=True)
    client = CompanyPKField(queryset=Client.objects.all(), required=False, allow_null=True)
    application_count = serializers.IntegerField(read_only=True, default=0)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    career_url = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "title",
            "slug",
            "description",
            "skills",
            "min_exp_months",
            "max_exp_months",
            "qualification",
            "salary_min",
            "salary_max",
            "location",
            "work_mode",
            "openings",
            "status",
            "close_reason",
            "screening_weights",
            "cutoffs",
            "blind_mode",
            "owner",
            "owner_name",
            "team",
            "client",
            "rounds",
            "application_count",
            "approved_by",
            "approved_at",
            "published_at",
            "closed_at",
            "career_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "slug",
            "status",
            "close_reason",
            "owner",
            "approved_by",
            "approved_at",
            "published_at",
            "closed_at",
            "created_at",
            "updated_at",
        ]

    def create(self, validated):
        from apps.jobs.services.jobs import replace_rounds

        rounds = validated.pop("rounds", [])
        job = super().create(validated)
        replace_rounds(job, rounds)
        return job

    def update(self, instance, validated):
        from apps.jobs.services.jobs import replace_rounds

        rounds = validated.pop("rounds", None)
        job = super().update(instance, validated)
        if rounds is not None:
            replace_rounds(job, rounds)
        return job

    def get_career_url(self, job) -> str | None:
        if not job.published_at:
            return None
        return f"{settings.CAREER_SITE_URL}/careers/{job.company.slug}/jobs/{job.slug}"

    def validate_skills(self, skills):
        seen, out = set(), []
        for s in skills:
            key = s["name"].strip().lower()
            if key and key not in seen:
                seen.add(key)
                out.append({"name": s["name"].strip(), "required": s["required"]})
        return out

    def validate_rounds(self, rounds):
        return _clean_rounds(rounds)

    def validate_screening_weights(self, w):
        if w is None:
            return w
        if not isinstance(w, dict) or set(w) != WEIGHT_KEYS:
            raise serializers.ValidationError(
                f"Give weights for: {', '.join(sorted(WEIGHT_KEYS))}."
            )
        if any(not isinstance(v, int) or v < 0 for v in w.values()) or sum(w.values()) != 100:
            raise serializers.ValidationError("Weights must be whole numbers that add up to 100.")
        return w

    def validate_cutoffs(self, c):
        if c is None:
            return c
        ok = (
            isinstance(c, dict)
            and set(c) == {"shortlist", "review"}
            and all(isinstance(v, int) and 0 <= v <= 100 for v in c.values())
            and c["shortlist"] > c["review"]
        )
        if not ok:
            raise serializers.ValidationError(
                'Use {"shortlist": 60, "review": 40}; shortlist must be above review.'
            )
        return c

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        if get("salary_min") and get("salary_max") and get("salary_min") > get("salary_max"):
            raise serializers.ValidationError(
                {"salary_max": "Maximum salary must be at least the minimum."}
            )
        if get("max_exp_months") is not None and get("max_exp_months") < (
            get("min_exp_months") or 0
        ):
            raise serializers.ValidationError(
                {"max_exp_months": "Maximum experience must be at least the minimum."}
            )
        return attrs


class ApproveSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class RejectSerializer(serializers.Serializer):
    comment = serializers.CharField(help_text="Why the job is sent back (required)")


class HoldSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class CloseSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=JobCloseReason.choices)
    note = serializers.CharField(required=False, allow_blank=True, default="")


# ------------------------------------------------------------------ public (career page)


class PublicJobSerializer(serializers.ModelSerializer):
    """Career page. No salary, owner, client, weights, cutoffs, approvals or internal ids."""

    skills = serializers.SerializerMethodField()
    rounds = serializers.SerializerMethodField()
    company = serializers.CharField(source="company.name")

    class Meta:
        model = Job
        fields = [
            "slug",
            "title",
            "company",
            "description",
            "skills",
            "min_exp_months",
            "max_exp_months",
            "qualification",
            "location",
            "work_mode",
            "openings",
            "rounds",
            "published_at",
        ]
        read_only_fields = fields

    def get_skills(self, job) -> list[str]:
        return [s["name"] for s in job.skills if isinstance(s, dict) and s.get("name")]

    def get_rounds(self, job) -> list[str]:
        """Round names only (so applicants know the steps); pass marks stay internal."""
        return [RoundType(r.round_type).label for r in job.rounds.all()]


class PublicCompanySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()


class ApplySerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(
        max_length=20, help_text="Mobile; 10-digit Indian numbers get +91"
    )
    cv = serializers.FileField(help_text="PDF or Word (.docx), up to 5 MB")
    source = serializers.SlugField(
        required=False, allow_blank=True, help_text="Source code, e.g. naukri (from feed links)"
    )
    referred_by = serializers.CharField(max_length=200, required=False, allow_blank=True)
    consent_data_use = serializers.BooleanField(
        help_text="Applicant agrees that their data is used for this and future hiring"
    )

    def validate_consent_data_use(self, value):
        if value is not True:
            raise serializers.ValidationError("Please agree to the data use notice to apply.")
        return value

    def validate_cv(self, f):
        if f.size > settings.CV_MAX_BYTES:
            raise serializers.ValidationError(
                f"The CV must be {settings.CV_MAX_BYTES // (1024 * 1024)} MB or smaller."
            )
        return f


class ApplyResponseSerializer(serializers.Serializer):
    reference = serializers.CharField()
    status = serializers.CharField()
    message = serializers.CharField()


# ------------------------------------------------------------------ staff: sources, applications


class SourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Source
        fields = ["id", "code", "name", "kind", "is_active"]


class ApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)
    candidate_name = serializers.CharField(source="candidate.full_name", read_only=True)
    source_code = serializers.CharField(source="source.code", read_only=True, default=None)

    class Meta:
        model = Application
        fields = [
            "id",
            "job",
            "job_title",
            "candidate",
            "candidate_name",
            "source",
            "source_code",
            "status",
            "status_reason",
            "status_changed_at",
            "applied_at",
            "owner",
            "team",
            "referred_by",
            "duplicate_match",
        ]
        read_only_fields = fields


class BulkUploadRequestSerializer(serializers.Serializer):
    job = CompanyPKField(queryset=Job.objects.all())
    files = serializers.ListField(
        child=serializers.FileField(), min_length=1, help_text="PDF / Word CVs, up to 50"
    )
    notify_candidates = serializers.BooleanField(default=True)

    def validate_files(self, files):
        if len(files) > settings.BULK_UPLOAD_MAX_FILES:
            raise serializers.ValidationError(
                f"Upload at most {settings.BULK_UPLOAD_MAX_FILES} CVs at a time."
            )
        return files


class BulkUploadItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = BulkUploadItem
        fields = ["id", "original_name", "status", "application", "error"]
        read_only_fields = fields


class BulkUploadSerializer(serializers.ModelSerializer):
    items = BulkUploadItemSerializer(many=True, read_only=True)

    class Meta:
        model = BulkUpload
        fields = [
            "id",
            "job",
            "uploaded_by",
            "notify_candidates",
            "status",
            "total",
            "created_count",
            "duplicate_count",
            "failed_count",
            "created_at",
            "finished_at",
            "items",
        ]
        read_only_fields = fields


class JobFeedSerializer(serializers.ModelSerializer):
    source = CompanyPKField(queryset=Source.objects.all(), required=False, allow_null=True)
    feed_url = serializers.SerializerMethodField()

    class Meta:
        model = JobFeed
        fields = ["id", "name", "format", "source", "is_active", "feed_url", "created_at"]
        read_only_fields = ["id", "feed_url", "created_at"]

    def get_feed_url(self, feed) -> str:
        request = self.context.get("request")
        path = f"/api/v1/public/{feed.company.slug}/feed.{feed.format}?feed={feed.token}"
        return request.build_absolute_uri(path) if request else path


class HiringCostSerializer(serializers.ModelSerializer):
    job = CompanyPKField(queryset=Job.objects.all(), required=False, allow_null=True)
    source = CompanyPKField(queryset=Source.objects.all(), required=False, allow_null=True)

    class Meta:
        model = HiringCost
        fields = ["id", "job", "source", "amount", "note", "spent_on", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        job = attrs.get("job", getattr(self.instance, "job", None))
        source = attrs.get("source", getattr(self.instance, "source", None))
        if not job and not source:
            raise serializers.ValidationError("Link the cost to a job, a source, or both.")
        return attrs
