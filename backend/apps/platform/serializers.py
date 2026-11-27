from __future__ import annotations

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.platform.models import (
    PORTAL_USER_TYPES,
    AuditLog,
    Channel,
    Company,
    Consent,
    ConsentKind,
    Integration,
    Language,
    MessageLog,
    MessageTemplate,
    Notification,
    Permission,
    Role,
    RolePermission,
    Scope,
    Subscription,
    Team,
    User,
    UserType,
)
from apps.platform.seed_data import DEFAULT_SETTINGS
from common.hashing import email_hash, normalize_phone

# --------------------------------------------------------------------------- auth


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    company = serializers.SlugField(required=False, allow_blank=True, help_text="Company slug")


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class OtpRequestSerializer(serializers.Serializer):
    company = serializers.SlugField()
    email = serializers.EmailField()
    user_type = serializers.ChoiceField(choices=PORTAL_USER_TYPES)


class OtpVerifySerializer(OtpRequestSerializer):
    code = serializers.RegexField(r"^\d{6}$", max_length=6)


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value: str) -> str:
        validate_password(value, self.context["request"].user)
        return value


class CompanyBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "slug", "logo_path", "timezone"]


class MeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    full_name = serializers.CharField()
    email = serializers.EmailField()
    user_type = serializers.CharField()
    company = CompanyBriefSerializer()
    roles = serializers.ListField(child=serializers.CharField())
    permissions = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text='{"jobs.read": ["own"], ...} — for hiding buttons only; the API enforces.',
    )


class LoginResponseSerializer(TokenPairSerializer):
    user = MeSerializer()


# --------------------------------------------------------------------------- company


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "slug", "legal_name", "logo_path", "timezone", "is_active"]
        read_only_fields = ["id", "slug", "is_active"]


class CompanySettingsSerializer(serializers.Serializer):
    """Partial update: send only the keys you change. Unknown keys are rejected."""

    settings = serializers.DictField()

    def validate_settings(self, value: dict) -> dict:
        unknown = sorted(set(value) - set(DEFAULT_SETTINGS))
        if unknown:
            raise serializers.ValidationError(f"Unknown settings: {', '.join(unknown)}")
        for key, val in value.items():
            default = DEFAULT_SETTINGS[key]
            if isinstance(default, bool):
                ok = isinstance(val, bool)
            elif isinstance(default, (int, float)):
                ok = isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0
            elif isinstance(default, dict):
                ok = isinstance(val, dict) and set(val) == set(default)
            else:
                ok = isinstance(val, type(default))
            if not ok:
                raise serializers.ValidationError(
                    f"{key}: expected the same shape as the default {default!r}"
                )
        for key in ("screening.weights", "round1.weights"):
            if key in value and sum(value[key].values()) != 100:
                raise serializers.ValidationError(f"{key} must add up to 100")
        if value.get("proctoring.third_strike_action", "freeze") not in ("freeze", "terminate"):
            raise serializers.ValidationError("proctoring.third_strike_action: freeze or terminate")
        return value


# --------------------------------------------------------------------------- teams, users, roles


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "name", "lead", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_lead(self, lead):
        if lead and lead.company_id != self.context["request"].company.pk:
            raise serializers.ValidationError("User not found.")
        return lead


class UserSerializer(serializers.ModelSerializer):
    email = serializers.EmailField()
    phone = serializers.CharField(required=False, allow_blank=True, help_text="+91XXXXXXXXXX")
    roles = serializers.SerializerMethodField()
    password = serializers.CharField(
        write_only=True, required=False, trim_whitespace=False, help_text="Staff only"
    )
    role_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "user_type",
            "team",
            "is_active",
            "roles",
            "role_ids",
            "password",
            "last_login",
            "created_at",
        ]
        read_only_fields = ["id", "is_active", "last_login", "created_at"]

    def get_roles(self, obj) -> list[str]:
        return [ur.role.name for ur in obj.user_roles.all()]

    def validate_user_type(self, value):
        if self.instance and value != self.instance.user_type:
            raise serializers.ValidationError("user_type cannot be changed.")
        if value == UserType.CANDIDATE:
            raise serializers.ValidationError("Candidates get accounts when they apply.")
        return value

    def validate_phone(self, value):
        try:
            return normalize_phone(value) if value else ""
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_team(self, team):
        if team and team.company_id != self.context["request"].company.pk:
            raise serializers.ValidationError("Team not found.")
        return team

    def validate(self, attrs):
        company = self.context["request"].company
        user_type = attrs.get("user_type", getattr(self.instance, "user_type", None))
        email = attrs.get("email")
        if email:
            clash = User.objects.filter(
                company=company, user_type=user_type, email_hash=email_hash(email)
            )
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"email": ["A user with this email exists."]})
        if attrs.get("password"):
            if user_type != UserType.STAFF:
                raise serializers.ValidationError(
                    {"password": ["Client users sign in with an email code."]}
                )
            validate_password(attrs["password"])
        role_ids = attrs.get("role_ids")
        if role_ids is not None:
            roles = list(Role.objects.filter(company=company, pk__in=role_ids))
            if len(roles) != len(set(role_ids)):
                raise serializers.ValidationError({"role_ids": ["Role not found."]})
            if any(r.user_type != user_type for r in roles):
                raise serializers.ValidationError(
                    {"role_ids": ["Role does not match the user type."]}
                )
            attrs["roles_objs"] = roles
        return attrs


class UserRolesSerializer(serializers.Serializer):
    role_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=True)


class RoleSerializer(serializers.ModelSerializer):
    user_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Role
        fields = ["id", "name", "description", "is_system", "user_type", "user_count"]
        read_only_fields = ["id", "is_system"]

    def validate(self, attrs):
        if self.instance and self.instance.is_system:
            if "name" in attrs and attrs["name"] != self.instance.name:
                raise serializers.ValidationError({"name": ["System roles cannot be renamed."]})
            if "user_type" in attrs and attrs["user_type"] != self.instance.user_type:
                raise serializers.ValidationError({"user_type": ["Cannot change for system role."]})
        company = self.context["request"].company
        name = attrs.get("name")
        if name:
            clash = Role.objects.filter(company=company, name=name)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"name": ["A role with this name exists."]})
        return attrs


class PermissionSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)

    class Meta:
        model = Permission
        fields = ["id", "module", "action", "code", "description"]


class RolePermissionItemSerializer(serializers.Serializer):
    permission_id = serializers.IntegerField()
    scope = serializers.ChoiceField(choices=Scope.choices)
    module = serializers.CharField(read_only=True)
    action = serializers.CharField(read_only=True)


class RolePermissionsSerializer(serializers.Serializer):
    permissions = RolePermissionItemSerializer(many=True)

    def to_representation(self, role):
        rows = RolePermission.objects.filter(role=role).select_related("permission")
        return {
            "permissions": [
                {
                    "permission_id": rp.permission_id,
                    "module": rp.permission.module,
                    "action": rp.permission.action,
                    "scope": rp.scope,
                }
                for rp in rows.order_by("permission__module", "permission__action")
            ]
        }


# --------------------------------------------------------------------------- messages


class MessageTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = [
            "id",
            "code",
            "channel",
            "language",
            "subject",
            "body",
            "is_active",
            "provider_template_id",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def validate(self, attrs):
        from django.template import TemplateSyntaxError

        from apps.platform.messaging.service import render

        for field in ("subject", "body"):
            if field in attrs:
                try:
                    render(attrs[field], {})
                except TemplateSyntaxError as exc:
                    raise serializers.ValidationError({field: [str(exc)]}) from exc
        company = self.context["request"].company
        key = {
            "code": attrs.get("code", getattr(self.instance, "code", None)),
            "channel": attrs.get("channel", getattr(self.instance, "channel", None)),
            "language": attrs.get("language", getattr(self.instance, "language", "en")),
        }
        clash = MessageTemplate.objects.filter(company=company, **key)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A template with this code/channel/language exists.")
        return attrs


class TemplatePreviewSerializer(serializers.Serializer):
    context = serializers.DictField(required=False, default=dict)
    subject = serializers.CharField(read_only=True)
    body = serializers.CharField(read_only=True)


class MessageLogSerializer(serializers.ModelSerializer):
    template_code = serializers.CharField(source="template.code", default="", read_only=True)

    class Meta:
        model = MessageLog
        fields = [
            "id",
            "channel",
            "template_code",
            "to_masked",
            "subject",
            "status",
            "provider",
            "provider_message_id",
            "error",
            "attempts",
            "related_type",
            "related_id",
            "sent_at",
            "created_at",
        ]


class MessageSendSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(help_text="Recipient user in your company")
    channel = serializers.ChoiceField(choices=Channel.choices)
    template_code = serializers.CharField()
    language = serializers.ChoiceField(choices=Language.choices, default="en")
    context = serializers.DictField(required=False, default=dict)


class MessageQueuedSerializer(serializers.Serializer):
    message_log_id = serializers.IntegerField()
    status = serializers.CharField()


# ---------------------------------------------------- notifications, audit, consent


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "link", "is_read", "read_at", "created_at"]
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default="", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor",
            "actor_name",
            "actor_type",
            "action",
            "object_type",
            "object_id",
            "reason",
            "changes",
            "ip",
            "created_at",
        ]
        read_only_fields = fields


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Consent
        fields = [
            "id",
            "user",
            "kind",
            "version",
            "granted",
            "context_type",
            "context_id",
            "ip",
            "created_at",
            "withdrawn_at",
        ]
        read_only_fields = ["id", "user", "ip", "created_at", "withdrawn_at"]

    def validate_kind(self, value):
        if value not in ConsentKind.values:
            raise serializers.ValidationError("Unknown consent kind.")
        return value


# --------------------------------------------------------------------------- billing, integrations


class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = [
            "plan",
            "seats",
            "status",
            "marketplace_subscription_id",
            "starts_at",
            "ends_at",
        ]
        read_only_fields = ["status", "marketplace_subscription_id", "starts_at", "ends_at"]


class IntegrationSerializer(serializers.ModelSerializer):
    config = serializers.DictField(write_only=True, required=False, help_text="Write-only secrets")
    configured_keys = serializers.SerializerMethodField()

    class Meta:
        model = Integration
        fields = [
            "id",
            "kind",
            "config",
            "configured_keys",
            "is_enabled",
            "status",
            "last_checked_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "last_checked_at", "updated_at"]

    def get_configured_keys(self, obj) -> list[str]:
        return sorted((obj.config or {}).keys())

    def validate_kind(self, value):
        company = self.context["request"].company
        clash = Integration.objects.filter(company=company, kind=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("This integration already exists.")
        return value

    def update(self, instance, validated_data):
        if "config" in validated_data:  # merge so the UI can update one secret at a time
            validated_data["config"] = {**(instance.config or {}), **validated_data["config"]}
        return super().update(instance, validated_data)


class IntegrationTestSerializer(serializers.Serializer):
    status = serializers.CharField()
    message = serializers.CharField()


class MarketplaceEventSerializer(serializers.Serializer):
    action = serializers.CharField()
    subscriptionId = serializers.CharField()  # noqa: N815 - Azure payload field name
    planId = serializers.CharField(required=False, allow_blank=True)  # noqa: N815
    quantity = serializers.IntegerField(required=False)
