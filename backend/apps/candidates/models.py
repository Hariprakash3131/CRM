"""M3 Candidates and AI screening (build guide Part C · M3).

Fairness (CLAUDE.md rule 3): gender and date of birth are stored only for HR records and blind
mode; the AI fairness filter removes them (and photo, name, college in blind mode) before any
prompt. Religion, caste and marital status are not collected at all.
"""

from django.db import models

from common.fields import EncryptedIntegerField, EncryptedTextField
from common.hashing import email_hash, normalize_email, normalize_phone, phone_hash
from common.models import CompanyScopedModel
from common.statuses import CandidateStatus, ScreeningDecision

USER = "platform.User"


class Gender(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other"
    UNDISCLOSED = "undisclosed", "Prefer not to say"


class Candidate(CompanyScopedModel):
    full_name = models.CharField(max_length=200)
    email = EncryptedTextField()
    email_hash = models.CharField(max_length=64)
    phone = EncryptedTextField(blank=True, default="")
    phone_hash = models.CharField(max_length=64, blank=True, default="")
    gender = models.CharField(max_length=12, choices=Gender.choices, default=Gender.UNDISCLOSED)
    date_of_birth = models.DateField(null=True, blank=True)
    photo_path = models.CharField(max_length=500, blank=True)
    location = models.CharField(max_length=120, blank=True)
    current_title = models.CharField(max_length=160, blank=True)
    current_company = models.CharField(max_length=160, blank=True)
    total_exp_months = models.PositiveIntegerField(default=0)
    current_ctc = EncryptedIntegerField(null=True, blank=True, help_text="Rupees per year")
    expected_ctc = EncryptedIntegerField(null=True, blank=True, help_text="Rupees per year")
    notice_days = models.PositiveSmallIntegerField(null=True, blank=True)
    availability = models.CharField(max_length=120, blank=True)
    highest_qualification = models.CharField(max_length=160, blank=True)
    user = models.OneToOneField(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="candidate_profile",
        help_text="Candidate portal login",
    )
    owner = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_candidates"
    )
    source = models.ForeignKey("jobs.Source", null=True, blank=True, on_delete=models.SET_NULL)
    profile_completed_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True, help_text="Data deletion request")

    class Meta:
        db_table = "candidates"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company", "email_hash"], name="uq_cand_company_email"),
        ]
        indexes = [
            models.Index(fields=["company", "phone_hash"], name="ix_cand_company_phone"),
            models.Index(fields=["company", "owner"], name="ix_cand_company_owner"),
        ]

    def __str__(self) -> str:
        return self.full_name

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        self.email_hash = email_hash(self.email)
        if self.phone:
            self.phone = normalize_phone(self.phone)
            self.phone_hash = phone_hash(self.phone)
        else:
            self.phone_hash = ""
        super().save(*args, **kwargs)


class FileKind(models.TextChoices):
    CV = "cv", "CV / resume"
    PHOTO = "photo", "Photo"
    OTHER = "other", "Other"


class ParseStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    PARSING = "parsing", "Parsing"
    PARSED = "parsed", "Parsed"
    NEEDS_OCR = "needs_ocr", "Scanned – needs OCR"
    FAILED = "failed", "Failed"


class CandidateFile(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="files")
    kind = models.CharField(max_length=10, choices=FileKind.choices, default=FileKind.CV)
    path = models.CharField(max_length=500, help_text="Blob path; never the file itself")
    original_name = models.CharField(max_length=255)
    mime = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField(default=0)
    text_hash = models.CharField(
        max_length=64,
        blank=True,
        db_index=True,
        help_text="Hash of extracted text (copied-CV check)",
    )
    parse_status = models.CharField(
        max_length=10, choices=ParseStatus.choices, default=ParseStatus.PENDING
    )
    extracted_text = EncryptedTextField(
        blank=True, default="", help_text="CV text (encrypted: it holds contact details)"
    )
    ocr_used = models.BooleanField(default=False)
    parsed_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "candidate_files"
        ordering = ["-created_at"]


class SkillSource(models.TextChoices):
    CV = "cv", "CV"
    CHATBOT = "chatbot", "Chatbot"
    MANUAL = "manual", "Manual"


class CandidateSkill(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="skills")
    name = models.CharField(max_length=80)
    normalized = models.CharField(max_length=80)
    years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    source = models.CharField(max_length=10, choices=SkillSource.choices, default=SkillSource.CV)

    class Meta:
        db_table = "candidate_skills"
        constraints = [
            models.UniqueConstraint(fields=["candidate", "normalized"], name="uq_cand_skill"),
        ]
        indexes = [models.Index(fields=["company", "normalized"], name="ix_skill_company_norm")]


class CandidateExperience(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="experience")
    company_name = models.CharField(max_length=160)
    title = models.CharField(max_length=160)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "candidate_experience"
        ordering = ["-start_date"]


class CandidateEducation(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="education")
    degree = models.CharField(max_length=120)
    field_of_study = models.CharField(max_length=120, blank=True)
    institution = models.CharField(max_length=200, blank=True, help_text="Hidden in blind mode")
    start_year = models.PositiveSmallIntegerField(null=True, blank=True)
    end_year = models.PositiveSmallIntegerField(null=True, blank=True)
    grade = models.CharField(max_length=40, blank=True)

    class Meta:
        db_table = "candidate_education"
        ordering = ["-end_year"]


class CandidateProject(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="projects")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    tech = models.JSONField(default=list, blank=True)
    url = models.URLField(blank=True)
    source = models.CharField(max_length=10, choices=SkillSource.choices, default=SkillSource.CV)

    class Meta:
        db_table = "candidate_projects"


class ScreeningResult(CompanyScopedModel):
    """AI match of one application. No score without reason and evidence (rule 3)."""

    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="screening_results"
    )
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    score = models.DecimalField(max_digits=5, decimal_places=2)
    breakdown = models.JSONField(help_text="{skills: 32, experience: 20, ...} weighted points")
    weights = models.JSONField(help_text="Weights used, for audit")
    matched_skills = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    experience_gap_months = models.IntegerField(default=0)
    reason = models.TextField()
    evidence = models.JSONField(help_text="CV lines used for the score")
    decision = models.CharField(max_length=20, choices=ScreeningDecision.choices)
    final_decision = models.CharField(max_length=20, choices=ScreeningDecision.choices)
    overridden_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    override_reason = models.TextField(blank=True)
    overridden_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "screening_results"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "final_decision"], name="ix_screen_company_decision"),
        ]


class CvFlag(CompanyScopedModel):
    class Kind(models.TextChoices):
        DUPLICATE_TEXT = "duplicate_text", "Same text as another CV"
        IMPOSSIBLE_DATES = "impossible_dates", "Impossible dates"
        OVERLAPPING_JOBS = "overlapping_jobs", "Overlapping jobs"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CONFIRMED = "confirmed", "Confirmed (fake / copied)"
        DISMISSED = "dismissed", "Dismissed"

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="cv_flags")
    file = models.ForeignKey(CandidateFile, null=True, blank=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    detail = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    reviewed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    review_reason = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cv_flags"
        indexes = [models.Index(fields=["company", "status"], name="ix_cvflag_company_status")]


class StatusHistory(CompanyScopedModel):
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="status_history"
    )
    from_status = models.CharField(max_length=30, choices=CandidateStatus.choices, blank=True)
    to_status = models.CharField(max_length=30, choices=CandidateStatus.choices)
    actor = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.TextField(blank=True)

    class Meta:
        db_table = "status_history"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["company", "to_status", "created_at"], name="ix_hist_status_time"),
        ]


class TimelineEvent(CompanyScopedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="timeline")
    application = models.ForeignKey(
        "jobs.Application", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    kind = models.CharField(max_length=60, help_text="e.g. status_changed, screened, violation")
    title = models.CharField(max_length=255)
    payload = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "timeline_events"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["company", "candidate", "created_at"], name="ix_timeline_cand"),
        ]


class TalentPoolEntry(CompanyScopedModel):
    candidate = models.OneToOneField(Candidate, on_delete=models.CASCADE, related_name="pool_entry")
    tags = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True)
    added_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "talent_pool"


class DataRequest(CompanyScopedModel):
    """DPDP Act: candidate downloads their data or asks for deletion (brief §6.5)."""

    class Kind(models.TextChoices):
        EXPORT = "export", "Download my data"
        DELETE = "delete", "Delete my data"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        DONE = "done", "Done"
        REJECTED = "rejected", "Rejected"

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="data_requests")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    file_path = models.CharField(max_length=500, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)
    reason = models.TextField(blank=True, help_text="Candidate's own words")
    handled_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handled_reason = models.TextField(blank=True)

    class Meta:
        db_table = "data_requests"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "kind", "status"], name="ix_datareq_status")]
