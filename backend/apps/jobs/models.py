"""M2 Jobs and applications (build guide Part C · M2)."""

from django.db import models

from common.models import CompanyScopedModel
from common.statuses import CandidateStatus, JobCloseReason, JobStatus

USER = "platform.User"


class WorkMode(models.TextChoices):
    ONSITE = "onsite", "On-site"
    REMOTE = "remote", "Remote"
    HYBRID = "hybrid", "Hybrid"


class Job(CompanyScopedModel):
    client = models.ForeignKey(
        "hiring.Client",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="jobs",
        help_text="Set for agency jobs (client portal)",
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220)
    description = models.TextField()
    skills = models.JSONField(default=list, help_text='[{"name": "Python", "required": true}, ...]')
    min_exp_months = models.PositiveIntegerField(default=0)
    max_exp_months = models.PositiveIntegerField(null=True, blank=True)
    qualification = models.CharField(max_length=200, blank=True)
    salary_min = models.PositiveIntegerField(
        null=True, blank=True, help_text="Rupees per year (CTC)"
    )
    salary_max = models.PositiveIntegerField(
        null=True, blank=True, help_text="Rupees per year (CTC)"
    )
    location = models.CharField(max_length=120, blank=True)
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices, default=WorkMode.ONSITE)
    openings = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=JobStatus.choices, default=JobStatus.DRAFT)
    close_reason = models.CharField(max_length=10, choices=JobCloseReason.choices, blank=True)
    screening_weights = models.JSONField(
        null=True, blank=True, help_text="Overrides company default 40/25/15/10/10"
    )
    cutoffs = models.JSONField(null=True, blank=True, help_text="Overrides company default 60/40")
    blind_mode = models.BooleanField(null=True, blank=True, help_text="Null = company setting")
    owner = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="owned_jobs")
    team = models.ForeignKey("platform.Team", null=True, blank=True, on_delete=models.SET_NULL)
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "jobs"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company", "slug"], name="uq_job_company_slug"),
        ]
        indexes = [
            models.Index(fields=["company", "status"], name="ix_job_company_status"),
            models.Index(fields=["company", "owner"], name="ix_job_company_owner"),
            models.Index(fields=["company", "client"], name="ix_job_company_client"),
        ]

    def __str__(self) -> str:
        return self.title


class RoundType(models.TextChoices):
    APTITUDE = "aptitude", "Aptitude test"
    AI_INTERVIEW = "ai_interview", "Round 1 – AI interview"
    ROUND2 = "round2", "Round 2 – coding / practical"
    CLIENT_REVIEW = "client_review", "Client review"
    HR_INTERVIEW = "hr_interview", "HR interview"


class JobRound(CompanyScopedModel):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="rounds")
    round_type = models.CharField(max_length=20, choices=RoundType.choices)
    order = models.PositiveSmallIntegerField()
    pass_mark = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Percent")
    config = models.JSONField(default=dict, blank=True, help_text="e.g. test_id, assessment_id")

    class Meta:
        db_table = "job_rounds"
        ordering = ["job", "order"]
        constraints = [
            models.UniqueConstraint(fields=["job", "order"], name="uq_jobround_order"),
        ]


class JobApproval(CompanyScopedModel):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="approvals")
    approver = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comment = models.TextField(blank=True)

    class Meta:
        db_table = "job_approvals"
        ordering = ["-created_at"]


class SourceKind(models.TextChoices):
    CAREER_PAGE = "career_page", "Career page"
    CANDIDATE_PORTAL = "candidate_portal", "Candidate portal"
    JOB_PORTAL = "job_portal", "Job portal"
    WHATSAPP = "whatsapp", "WhatsApp"
    REFERRAL = "referral", "Referral"
    BULK_UPLOAD = "bulk_upload", "Bulk CV upload"
    EMAIL = "email", "Application email"
    CHATBOT = "chatbot", "Chatbot"
    OTHER = "other", "Other"


class Source(CompanyScopedModel):
    code = models.SlugField(max_length=40)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=20, choices=SourceKind.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "sources"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["company", "code"], name="uq_source_company_code"),
        ]

    def __str__(self) -> str:
        return self.name


class DuplicateMatch(models.TextChoices):
    EMAIL = "email", "Same email"
    PHONE = "phone", "Same phone"
    EMAIL_PHONE = "email_phone", "Same email and phone"


class Application(CompanyScopedModel):
    """One candidate applying to one job. `status` is the candidate status from the brief."""

    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="applications")
    candidate = models.ForeignKey(
        "candidates.Candidate", on_delete=models.PROTECT, related_name="applications"
    )
    source = models.ForeignKey(Source, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(
        max_length=30, choices=CandidateStatus.choices, default=CandidateStatus.APPLIED
    )
    status_reason = models.TextField(blank=True)
    status_changed_at = models.DateTimeField(null=True, blank=True)
    applied_at = models.DateTimeField()
    owner = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_applications",
        help_text="Recruiter responsible (defaults to the job owner)",
    )
    team = models.ForeignKey("platform.Team", null=True, blank=True, on_delete=models.SET_NULL)
    referred_by = models.CharField(max_length=200, blank=True)
    duplicate_match = models.CharField(
        max_length=12,
        choices=DuplicateMatch.choices,
        blank=True,
        help_text="Set when the applicant matched an existing candidate (email and/or phone)",
    )

    class Meta:
        db_table = "applications"
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(fields=["job", "candidate"], name="uq_application_job_cand"),
        ]
        indexes = [
            models.Index(fields=["company", "status"], name="ix_app_company_status"),
            models.Index(fields=["company", "job", "status"], name="ix_app_company_job_status"),
            models.Index(fields=["company", "owner"], name="ix_app_company_owner"),
            models.Index(fields=["company", "applied_at"], name="ix_app_company_applied"),
        ]


class ApplicationEmail(CompanyScopedModel):
    message_id = models.CharField(max_length=255)
    from_hash = models.CharField(max_length=64)
    subject = models.CharField(max_length=255, blank=True)
    received_at = models.DateTimeField()
    processed = models.BooleanField(default=False)
    application = models.ForeignKey(
        Application, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    error = models.TextField(blank=True)

    class Meta:
        db_table = "application_emails"
        constraints = [
            models.UniqueConstraint(fields=["company", "message_id"], name="uq_appemail_msgid"),
        ]


class JobFeed(CompanyScopedModel):
    class Format(models.TextChoices):
        XML = "xml", "XML"
        JSON = "json", "JSON"

    name = models.CharField(max_length=80, help_text="e.g. Naukri, Indeed")
    format = models.CharField(max_length=4, choices=Format.choices, default=Format.XML)
    token = models.CharField(max_length=64, unique=True)
    source = models.ForeignKey(
        Source,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Applications through this feed's apply links are counted for this source",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "job_feeds"
        ordering = ["name"]


class HiringCost(CompanyScopedModel):
    job = models.ForeignKey(Job, null=True, blank=True, on_delete=models.SET_NULL)
    source = models.ForeignKey(Source, null=True, blank=True, on_delete=models.SET_NULL)
    amount = models.PositiveIntegerField(help_text="Rupees")
    note = models.CharField(max_length=255, blank=True)
    spent_on = models.DateField()

    class Meta:
        db_table = "hiring_costs"
        indexes = [models.Index(fields=["company", "spent_on"], name="ix_cost_company_date")]


class BulkUpload(CompanyScopedModel):
    """One bulk CV upload by a recruiter; each file is processed by Celery (poll this row)."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        DONE = "done", "Done"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="bulk_uploads")
    uploaded_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    notify_candidates = models.BooleanField(default=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.QUEUED)
    total = models.PositiveIntegerField(default=0)
    created_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "bulk_uploads"
        ordering = ["-created_at"]


class BulkUploadItem(CompanyScopedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CREATED = "created", "New candidate"
        LINKED = "linked", "Linked to existing candidate"
        ALREADY_APPLIED = "already_applied", "Already applied"
        FAILED = "failed", "Failed"

    upload = models.ForeignKey(BulkUpload, on_delete=models.CASCADE, related_name="items")
    original_name = models.CharField(max_length=255)
    path = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    application = models.ForeignKey(
        Application, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    error = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "bulk_upload_items"
        ordering = ["id"]
