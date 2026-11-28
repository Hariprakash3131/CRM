"""M1 Platform tables (build guide Part C · M1)."""

from __future__ import annotations

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import F

from common.fields import EncryptedJSONField, EncryptedTextField
from common.hashing import email_hash, normalize_email, normalize_phone, phone_hash
from common.models import CompanyScopedModel, CompanyScopedQuerySet, TimeStampedModel


class UserType(models.TextChoices):
    STAFF = "staff", "Staff"
    CLIENT = "client", "Client"
    CANDIDATE = "candidate", "Candidate"


PORTAL_USER_TYPES = [(UserType.CLIENT.value, "Client"), (UserType.CANDIDATE.value, "Candidate")]


class Scope(models.TextChoices):
    ALL = "all", "All"
    TEAM = "team", "Team"
    OWN = "own", "Own"
    ASSIGNED = "assigned", "Assigned"


class Channel(models.TextChoices):
    EMAIL = "email", "Email"
    SMS = "sms", "SMS"
    WHATSAPP = "whatsapp", "WhatsApp"


class Language(models.TextChoices):
    EN = "en", "English"
    TA = "ta", "Tamil"
    HI = "hi", "Hindi"


# --------------------------------------------------------------------------- tenant


class Company(TimeStampedModel):
    """The tenant. The only table without company_id."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)
    legal_name = models.CharField(max_length=255, blank=True)
    logo_path = models.CharField(max_length=500, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    is_active = models.BooleanField(default=True)
    is_platform = models.BooleanField(default=False, help_text="Our own support company")

    class Meta:
        db_table = "companies"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Team(CompanyScopedModel):
    name = models.CharField(max_length=120)
    lead = models.ForeignKey(
        "platform.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "teams"
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="uq_team_company_name")
        ]
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


# --------------------------------------------------------------------------- users


class UserManager(BaseUserManager.from_queryset(CompanyScopedQuerySet)):
    use_in_migrations = True

    def create_user(
        self,
        *,
        company: Company,
        email: str,
        user_type: str = UserType.STAFF,
        password: str | None = None,
        **extra,
    ) -> User:
        user = self.model(company=company, user_type=user_type, email=email, **extra)
        if password and user_type == UserType.STAFF:
            user.set_password(password)
        else:
            user.set_unusable_password()  # portal users log in with email OTP only
        user.save()
        return user


class User(AbstractBaseUser, CompanyScopedModel):
    """Staff, client and candidate accounts. Email/phone encrypted; look-ups via *_hash."""

    user_type = models.CharField(max_length=12, choices=UserType.choices, db_index=True)
    full_name = models.CharField(max_length=200)
    email = EncryptedTextField()
    email_hash = models.CharField(max_length=64)
    phone = EncryptedTextField(blank=True, default="")
    phone_hash = models.CharField(max_length=64, blank=True, default="")
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)
    is_active = models.BooleanField(default=True)
    is_platform_admin = models.BooleanField(
        default=False, help_text="Support staff who may act in other companies (audited)"
    )
    is_superuser = models.BooleanField(default=False, help_text="Django admin access only")
    perm_version = models.PositiveIntegerField(
        default=1, help_text="Bumped when roles change; invalidates the cached permission map"
    )
    login_key = models.CharField(
        max_length=120, unique=True, editable=False, help_text="company:user_type:email_hash"
    )

    objects = UserManager()

    USERNAME_FIELD = "login_key"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "users"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "user_type", "email_hash"], name="uq_user_company_type_email"
            )
        ]
        indexes = [
            models.Index(fields=["company", "user_type"], name="ix_user_company_type"),
            models.Index(fields=["email_hash"], name="ix_user_email_hash"),
            models.Index(fields=["company", "phone_hash"], name="ix_user_company_phone"),
        ]
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.user_type})"

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        self.email_hash = email_hash(self.email)
        if self.phone:
            self.phone = normalize_phone(self.phone)
            self.phone_hash = phone_hash(self.phone)
        else:
            self.phone_hash = ""
        self.login_key = f"{self.company_id}:{self.user_type}:{self.email_hash}"
        super().save(*args, **kwargs)

    # Django admin compatibility (no Django groups/permissions; CRM roles are separate).
    @property
    def is_staff(self) -> bool:
        return self.is_superuser and self.is_active

    def has_perm(self, perm, obj=None) -> bool:
        return self.is_superuser and self.is_active

    def has_module_perms(self, app_label) -> bool:
        return self.is_superuser and self.is_active

    def bump_perm_version(self) -> None:
        User.objects.filter(pk=self.pk).update(perm_version=F("perm_version") + 1)
        self.refresh_from_db(fields=["perm_version"])


# --------------------------------------------------------------------------- roles


class Role(CompanyScopedModel):
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255, blank=True)
    is_system = models.BooleanField(default=False, help_text="Seeded role; cannot be deleted")
    user_type = models.CharField(max_length=12, choices=UserType.choices, default=UserType.STAFF)

    class Meta:
        db_table = "roles"
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="uq_role_company_name")
        ]
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Permission(CompanyScopedModel):
    """Catalogue of module.action, seeded per company (so every table has company_id)."""

    module = models.CharField(max_length=40)
    action = models.CharField(max_length=40)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "module", "action"], name="uq_perm_company_module_action"
            )
        ]
        ordering = ["module", "action"]

    @property
    def code(self) -> str:
        return f"{self.module}.{self.action}"

    def __str__(self) -> str:
        return self.code


class RolePermission(CompanyScopedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="+")
    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.ALL)

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="uq_role_permission")
        ]


class UserRole(CompanyScopedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    assigned_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "user_roles"
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="uq_user_role")]


# --------------------------------------------------------------------------- settings


class CompanySetting(CompanyScopedModel):
    key = models.CharField(max_length=80)
    value = models.JSONField()
    updated_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "company_settings"
        constraints = [
            models.UniqueConstraint(fields=["company", "key"], name="uq_setting_company_key")
        ]


# --------------------------------------------------------------------------- messages


class MessageTemplate(CompanyScopedModel):
    code = models.CharField(max_length=80, help_text="e.g. otp_login, shortlisted")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.EN)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField(help_text="Django template syntax, e.g. Hello {{ name }}")
    is_active = models.BooleanField(default=True)
    provider_template_id = models.CharField(
        max_length=120, blank=True, help_text="MSG91 flow id / WhatsApp approved template name"
    )

    class Meta:
        db_table = "message_templates"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code", "channel", "language"], name="uq_template_code"
            )
        ]
        ordering = ["code", "channel", "language"]


class MessageStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    SENT = "sent", "Sent"
    DELIVERED = "delivered", "Delivered"
    FAILED = "failed", "Failed"


class MessageLog(CompanyScopedModel):
    template = models.ForeignKey(
        MessageTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    to_address = EncryptedTextField(help_text="Encrypted recipient (email / +91 phone)")
    to_hash = models.CharField(max_length=64, db_index=True)
    to_masked = models.CharField(max_length=120)
    subject = models.CharField(max_length=255, blank=True)
    body = EncryptedTextField(help_text="Encrypted: may contain OTP codes")
    status = models.CharField(
        max_length=10, choices=MessageStatus.choices, default=MessageStatus.QUEUED
    )
    provider = models.CharField(max_length=30, blank=True)
    provider_message_id = models.CharField(max_length=200, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    related_type = models.CharField(max_length=60, blank=True)
    related_id = models.BigIntegerField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "message_logs"
        indexes = [
            models.Index(fields=["company", "created_at"], name="ix_msglog_company_created"),
            models.Index(fields=["company", "status"], name="ix_msglog_company_status"),
        ]
        ordering = ["-created_at"]


class Notification(CompanyScopedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=60)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=500, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications"
        indexes = [
            models.Index(fields=["company", "user", "is_read"], name="ix_notif_user_read"),
        ]
        ordering = ["-created_at"]


# --------------------------------------------------------------------------- audit, consent, otp


class AuditLog(CompanyScopedModel):
    """Append-only. The app never updates or deletes rows (rule 7)."""

    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    actor_type = models.CharField(max_length=12, blank=True)
    action = models.CharField(max_length=80, db_index=True)
    object_type = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    reason = models.TextField(blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "audit_logs"
        indexes = [
            models.Index(fields=["company", "created_at"], name="ix_audit_company_created"),
            models.Index(fields=["company", "object_type", "object_id"], name="ix_audit_object"),
            models.Index(fields=["company", "actor"], name="ix_audit_actor"),
        ]
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("audit_logs rows are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("audit_logs rows are append-only")


class ConsentKind(models.TextChoices):
    DATA_USE = "data_use", "Data use"
    RECORDING = "recording", "Recording"
    PROCTORING = "proctoring", "Proctoring"


class Consent(CompanyScopedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="consents")
    kind = models.CharField(max_length=12, choices=ConsentKind.choices)
    version = models.CharField(max_length=20, default="1.0")
    granted = models.BooleanField()
    context_type = models.CharField(max_length=60, blank=True, help_text="e.g. test_attempt")
    context_id = models.BigIntegerField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "consents"
        indexes = [models.Index(fields=["company", "user", "kind"], name="ix_consent_user_kind")]
        ordering = ["-created_at"]


class OtpPurpose(models.TextChoices):
    LOGIN = "login", "Portal login"
    OFFER_ACCEPT = "offer_accept", "Offer acceptance"


class OtpCode(CompanyScopedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="otp_codes")
    purpose = models.CharField(max_length=20, choices=OtpPurpose.choices)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    used_at = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "otp_codes"
        indexes = [
            models.Index(fields=["company", "user", "purpose", "used_at"], name="ix_otp_lookup")
        ]
        ordering = ["-created_at"]


# --------------------------------------------------------------------------- billing, integrations


class Subscription(CompanyScopedModel):
    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        CANCELLED = "cancelled", "Cancelled"

    plan = models.CharField(max_length=40, default="trial")
    seats = models.PositiveIntegerField(default=5)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.TRIAL)
    marketplace_subscription_id = models.CharField(max_length=120, blank=True, db_index=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "subscriptions"


class IntegrationKind(models.TextChoices):
    SMTP = "smtp", "SMTP / Outlook"
    MSG91 = "msg91", "MSG91 SMS"
    WHATSAPP = "whatsapp", "WhatsApp Business Cloud"
    OUTLOOK = "outlook", "Outlook calendar (Graph)"
    GOOGLE = "google", "Google Calendar"
    TEAMS = "teams", "Microsoft Teams"
    AZURE_OPENAI = "azure_openai", "Azure OpenAI"
    APP_MAILBOX = "app_mailbox", "Application mailbox (IMAP)"


class Integration(CompanyScopedModel):
    kind = models.CharField(max_length=20, choices=IntegrationKind.choices)
    config = EncryptedJSONField(null=True, blank=True, help_text="Secrets; write-only via API")
    is_enabled = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default="not_checked")
    last_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "integrations"
        constraints = [
            models.UniqueConstraint(fields=["company", "kind"], name="uq_integration_kind")
        ]
        ordering = ["kind"]
