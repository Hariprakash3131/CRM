"""M7 Client portal, HR interview, offer, onboarding (build guide Part C · M7). Brief §6.3–6.4."""

from django.db import models

from common.fields import EncryptedIntegerField, EncryptedJSONField, EncryptedTextField
from common.models import CompanyScopedModel
from common.statuses import HRDecision, OfferStatus

USER = "platform.User"


class Client(CompanyScopedModel):
    """An agency client (the company we recruit for)."""

    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=120, blank=True)
    contact_name = models.CharField(max_length=200, blank=True)
    contact_email = EncryptedTextField(blank=True, default="")
    contact_phone = EncryptedTextField(blank=True, default="")
    owner = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_clients"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "clients"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ClientUser(CompanyScopedModel):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="client_users")
    user = models.OneToOneField(USER, on_delete=models.CASCADE, related_name="client_link")

    class Meta:
        db_table = "client_users"


class JobRequest(CompanyScopedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONVERTED = "converted", "Converted to job"
        REJECTED = "rejected", "Rejected"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="job_requests")
    requested_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=200)
    description = models.TextField()
    skills = models.JSONField(default=list, blank=True)
    openings = models.PositiveIntegerField(default=1)
    budget_min = models.PositiveIntegerField(null=True, blank=True, help_text="Rupees per year")
    budget_max = models.PositiveIntegerField(null=True, blank=True, help_text="Rupees per year")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    job = models.ForeignKey(
        "jobs.Job", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "job_requests"


class CandidateShare(CompanyScopedModel):
    """Recruiter shares a shortlisted candidate with the client (clients see only these)."""

    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="client_shares"
    )
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="shares")
    shared_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    note = models.TextField(blank=True)

    class Meta:
        db_table = "candidate_shares"
        constraints = [
            models.UniqueConstraint(fields=["application", "client"], name="uq_share_app_client"),
        ]


class ClientFeedback(CompanyScopedModel):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved for interview"
        REJECTED = "rejected", "Rejected"
        COMMENT = "comment", "Comment only"

    share = models.ForeignKey(CandidateShare, on_delete=models.CASCADE, related_name="feedback")
    author = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comment = models.TextField(blank=True)

    class Meta:
        db_table = "client_feedback"


class HRFeedback(CompanyScopedModel):
    """Feedback and reason are required before Selected / Rejected / On hold (brief §6.3)."""

    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="hr_feedback"
    )
    interview = models.ForeignKey(
        "interviews.Interview", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    decision = models.CharField(max_length=10, choices=HRDecision.choices)
    reason = models.TextField()
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "hr_feedback"


class HireConfidenceReport(CompanyScopedModel):
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="hire_confidence_reports"
    )
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    score = models.DecimalField(max_digits=5, decimal_places=2)
    summary = models.TextField()
    evidence = models.JSONField(default=list)
    pdf_path = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "hire_confidence_reports"


class OfferTemplate(CompanyScopedModel):
    name = models.CharField(max_length=120)
    body = models.TextField(help_text="HTML with {{ placeholders }}, rendered to PDF by WeasyPrint")
    validity_days = models.PositiveSmallIntegerField(default=7)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "offer_templates"


class Offer(CompanyScopedModel):
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="offers"
    )
    template = models.ForeignKey(OfferTemplate, null=True, blank=True, on_delete=models.SET_NULL)
    designation = models.CharField(max_length=160)
    ctc = EncryptedIntegerField(help_text="Rupees per year")
    breakup = EncryptedJSONField(null=True, blank=True, help_text="CTC breakup")
    joining_date = models.DateField()
    location = models.CharField(max_length=120)
    probation_months = models.PositiveSmallIntegerField(default=6)
    terms = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=OfferStatus.choices, default=OfferStatus.DRAFT)
    created_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_ip = models.GenericIPAddressField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)
    decline_reason = models.TextField(blank=True)
    pdf_path = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "offers"
        indexes = [
            models.Index(fields=["company", "status"], name="ix_offer_company_status"),
            models.Index(fields=["company", "status", "valid_until"], name="ix_offer_expiry"),
            models.Index(fields=["status", "valid_until"], name="ix_offer_clock"),
        ]


class DocumentKind(models.TextChoices):
    ID_PROOF = "id_proof", "ID proof"
    ADDRESS_PROOF = "address_proof", "Address proof"
    EDUCATION = "education", "Education certificates"
    EXPERIENCE = "experience", "Experience letter"
    RELIEVING = "relieving", "Relieving letter"
    PAYSLIP = "payslip", "Last payslips"
    BANK = "bank", "Bank details"
    PHOTO = "photo", "Photo"


class DocumentStatus(models.TextChoices):
    PENDING = "pending", "Waiting for upload"
    UPLOADED = "uploaded", "Uploaded"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


class OnboardingDocument(CompanyScopedModel):
    """Files sit in Azure Blob (encrypted at rest); the DB keeps only the path."""

    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="onboarding_documents"
    )
    kind = models.CharField(max_length=15, choices=DocumentKind.choices)
    path = models.CharField(max_length=500, blank=True)
    original_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=10, choices=DocumentStatus.choices, default=DocumentStatus.PENDING
    )
    reject_reason = models.TextField(blank=True)
    verified_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "onboarding_documents"
        constraints = [
            models.UniqueConstraint(fields=["application", "kind"], name="uq_onboarding_doc_kind"),
        ]


class Joining(CompanyScopedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Joining date confirmed"
        JOINED = "joined", "Joined"
        NOT_JOINED = "not_joined", "Not joined"

    application = models.OneToOneField(
        "jobs.Application", on_delete=models.CASCADE, related_name="joining"
    )
    joining_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    joined_on = models.DateField(null=True, blank=True)
    reason = models.TextField(blank=True)

    class Meta:
        db_table = "joinings"
        indexes = [models.Index(fields=["status", "joining_date"], name="ix_joining_reminder")]
