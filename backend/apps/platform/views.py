"""M1 Platform API (build guide Part D · M1)."""

from __future__ import annotations

import hmac

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.platform import serializers as s
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound, find_template, render
from apps.platform.models import (
    AuditLog,
    Consent,
    Integration,
    MessageLog,
    MessageTemplate,
    Notification,
    Permission,
    Role,
    RolePermission,
    Subscription,
    Team,
    User,
    UserRole,
    UserType,
)
from apps.platform.services import auth as auth_service
from apps.platform.services.audit import client_ip, log_event
from apps.platform.services.company_settings import get_settings, update_settings
from apps.platform.services.permissions import bump_users_with_role, get_permission_map
from common.audit import AuditMixin
from common.exceptions import APIError
from common.permissions import HasModulePermission, IsCandidateUser, IsStaffUser
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet, CompanyScopedMixin

STAFF_MODULE = [IsAuthenticated, IsStaffUser, HasModulePermission]


def me_payload(user: User, company=None) -> dict:
    company = company or user.company
    return {
        "id": user.pk,
        "full_name": user.full_name,
        "email": user.email,
        "user_type": user.user_type,
        "company": s.CompanyBriefSerializer(company).data,
        "roles": [ur.role.name for ur in user.user_roles.select_related("role")],
        "permissions": get_permission_map(user),
    }


# =========================================================================== auth


@extend_schema(tags=["auth"])
class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(
        summary="Staff login (email + password)",
        request=s.LoginSerializer,
        responses={200: s.LoginResponseSerializer},
    )
    def post(self, request):
        data = s.LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = auth_service.staff_login(
            email=data.validated_data["email"],
            password=data.validated_data["password"],
            company_slug=data.validated_data.get("company") or None,
            request=request,
        )
        return Response({**auth_service.issue_tokens(user), "user": me_payload(user)})


@extend_schema(tags=["auth"])
class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(
        summary="Rotate the refresh token",
        request=s.RefreshSerializer,
        responses={200: s.TokenPairSerializer},
    )
    def post(self, request):
        data = s.RefreshSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            old = RefreshToken(data.validated_data["refresh"])
        except TokenError as exc:
            raise APIError("token_invalid", "Session expired. Sign in again.", 401) from exc
        user = User.objects.select_related("company").filter(pk=old.get("user_id")).first()
        if (
            user is None
            or not user.is_active
            or not user.company.is_active
            or old.get("company_id") != user.company_id
            or old.get("user_type") != user.user_type
        ):
            raise APIError("token_invalid", "Session expired. Sign in again.", 401)
        old.blacklist()
        return Response(auth_service.issue_tokens(user))


@extend_schema(tags=["auth"])
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Log out (blacklist the refresh token)",
        request=s.RefreshSerializer,
        responses={204: None},
    )
    def post(self, request):
        data = s.RefreshSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            token = RefreshToken(data.validated_data["refresh"])
        except TokenError:
            return Response(status=status.HTTP_204_NO_CONTENT)  # already invalid: fine
        if str(token.get("user_id")) != str(request.user.pk):  # simplejwt stores it as str
            raise APIError("token_invalid", "This token belongs to another user.", 403)
        token.blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Current user, company, roles and permission map", responses={200: s.MeSerializer}
    )
    def get(self, request):
        return Response(me_payload(request.user, request.company))


@extend_schema(tags=["auth"])
class OtpRequestView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(
        summary="Portal login step 1: email a 6-digit code (client / candidate)",
        description="Always answers 202 so the response does not reveal whether the email exists.",
        request=s.OtpRequestSerializer,
        responses={202: None},
    )
    def post(self, request):
        data = s.OtpRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        auth_service.request_otp(
            company_slug=data.validated_data["company"],
            email=data.validated_data["email"],
            user_type=data.validated_data["user_type"],
            request=request,
        )
        return Response(status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["auth"])
class OtpVerifyView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(
        summary="Portal login step 2: verify the code, get tokens",
        request=s.OtpVerifySerializer,
        responses={200: s.LoginResponseSerializer},
    )
    def post(self, request):
        data = s.OtpVerifySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = auth_service.verify_otp(
            company_slug=data.validated_data["company"],
            email=data.validated_data["email"],
            user_type=data.validated_data["user_type"],
            code=data.validated_data["code"],
            request=request,
        )
        return Response({**auth_service.issue_tokens(user), "user": me_payload(user)})


@extend_schema(tags=["auth"])
class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated, IsStaffUser]

    @extend_schema(
        summary="Change own password", request=s.PasswordChangeSerializer, responses={204: None}
    )
    def post(self, request):
        data = s.PasswordChangeSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(data.validated_data["old_password"]):
            raise APIError("invalid_credentials", "Current password is incorrect.")
        user.set_password(data.validated_data["new_password"])
        user.save(update_fields=["password"])
        log_event(
            company=user.company,
            actor=user,
            action="auth.password_change",
            obj=user,
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# =========================================================================== company


@extend_schema(tags=["company"])
class CompanyView(APIView):
    permission_classes = STAFF_MODULE
    module = "settings"

    @extend_schema(summary="Current company", responses={200: s.CompanySerializer})
    def get(self, request):
        return Response(s.CompanySerializer(request.company).data)

    @extend_schema(
        summary="Update company profile",
        request=s.CompanySerializer,
        responses={200: s.CompanySerializer},
    )
    def patch(self, request):
        ser = s.CompanySerializer(request.company, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        log_event(
            company=request.company,
            actor=request.user,
            action="company.update",
            obj=request.company,
            changes=ser.validated_data,
            request=request,
        )
        return Response(ser.data)


@extend_schema(tags=["company"])
class CompanySettingsView(APIView):
    permission_classes = STAFF_MODULE
    module = "settings"

    @extend_schema(
        summary="All settings (defaults from brief §6 + saved values)",
        responses={200: s.CompanySettingsSerializer},
    )
    def get(self, request):
        return Response({"settings": get_settings(request.company)})

    @extend_schema(
        summary="Change settings (send only changed keys)",
        request=s.CompanySettingsSerializer,
        responses={200: s.CompanySettingsSerializer},
    )
    def put(self, request):
        ser = s.CompanySettingsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        changes = update_settings(request.company, ser.validated_data["settings"], request.user)
        if changes:
            log_event(
                company=request.company,
                actor=request.user,
                action="settings.update",
                object_type="company_settings",
                object_id=request.company.pk,
                changes=changes,
                request=request,
            )
        return Response({"settings": get_settings(request.company)})


@extend_schema(tags=["company"])
class SubscriptionView(APIView):
    permission_classes = STAFF_MODULE
    module = "settings"

    def _get(self, request) -> Subscription:
        sub, _ = Subscription.objects.get_or_create(company=request.company)
        return sub

    @extend_schema(summary="Subscription (plan, seats)", responses={200: s.SubscriptionSerializer})
    def get(self, request):
        return Response(s.SubscriptionSerializer(self._get(request)).data)

    @extend_schema(
        summary="Change plan / seats",
        request=s.SubscriptionSerializer,
        responses={200: s.SubscriptionSerializer},
    )
    def put(self, request):
        ser = s.SubscriptionSerializer(self._get(request), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        log_event(
            company=request.company,
            actor=request.user,
            action="subscription.update",
            obj=ser.instance,
            changes=ser.validated_data,
            request=request,
        )
        return Response(ser.data)


@extend_schema(tags=["company"])
class MarketplaceWebhookView(APIView):
    """Azure Marketplace SaaS webhook. TODO(staging): validate the Azure AD bearer token as per
    Microsoft's SaaS fulfillment docs; until then a shared secret header guards it."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Azure Marketplace subscription events",
        request=s.MarketplaceEventSerializer,
        responses={202: None},
    )
    def post(self, request):
        secret = settings.MARKETPLACE_WEBHOOK_SECRET
        given = request.META.get("HTTP_X_MARKETPLACE_TOKEN", "")
        if not secret or not hmac.compare_digest(secret, given):
            raise APIError("signature_invalid", "Invalid webhook token.", 401)
        data = s.MarketplaceEventSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        sub = Subscription.objects.filter(
            marketplace_subscription_id=data.validated_data["subscriptionId"]
        ).first()
        if sub:
            status_map = {
                "Unsubscribe": "cancelled",
                "Suspend": "suspended",
                "Reinstate": "active",
                "ChangePlan": sub.status,
                "ChangeQuantity": sub.status,
            }
            sub.status = status_map.get(data.validated_data["action"], sub.status)
            sub.plan = data.validated_data.get("planId") or sub.plan
            sub.seats = data.validated_data.get("quantity") or sub.seats
            sub.save()
            log_event(
                company=sub.company_id,
                action="subscription.marketplace_event",
                obj=sub,
                changes=data.validated_data,
                request=request,
            )
        return Response(status=status.HTTP_202_ACCEPTED)


# =========================================================================== users, teams, roles


@extend_schema(tags=["users"])
class TeamViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Team.objects.all()
    serializer_class = s.TeamSerializer
    module = "settings"


@extend_schema(
    tags=["users"],
    parameters=[
        OpenApiParameter("user_type", str, enum=["staff", "client"], required=False),
        OpenApiParameter("is_active", bool, required=False),
    ],
)
class UserViewSet(AuditMixin, BaseCompanyViewSet):
    """Staff and client users. Users are deactivated, never deleted (audit history)."""

    queryset = User.objects.exclude(user_type=UserType.CANDIDATE).prefetch_related(
        "user_roles__role"
    )
    serializer_class = s.UserSerializer
    module = "settings"
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    action_permissions = {
        "roles": "read",
        "set_roles": "update",
        "deactivate": "update",
        "activate": "update",
    }
    audit_object_type = "user"

    def get_queryset(self):
        qs = super().get_queryset()
        user_type = self.request.query_params.get("user_type")
        if user_type in (UserType.STAFF, UserType.CLIENT):
            qs = qs.filter(user_type=user_type)
        is_active = self.request.query_params.get("is_active")
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=is_active == "true")
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        roles = serializer.validated_data.pop("roles_objs", [])
        serializer.validated_data.pop("role_ids", None)
        password = serializer.validated_data.pop("password", None)
        user = User.objects.create_user(
            company=self.request.company, password=password, **serializer.validated_data
        )
        UserRole.objects.bulk_create(
            [
                UserRole(
                    company=self.request.company, user=user, role=r, assigned_by=self.request.user
                )
                for r in roles
            ]
        )
        serializer.instance = user
        self._log("create", user, {"roles": [r.name for r in roles], "user_type": user.user_type})

    def perform_update(self, serializer):
        serializer.validated_data.pop("roles_objs", None)
        serializer.validated_data.pop("role_ids", None)
        password = serializer.validated_data.pop("password", None)
        super().perform_update(serializer)
        if password:
            serializer.instance.set_password(password)
            serializer.instance.save(update_fields=["password"])
            self._log("password_reset", serializer.instance)

    @extend_schema(summary="Roles of a user", responses={200: s.UserRolesSerializer})
    @action(detail=True, methods=["get"])
    def roles(self, request, pk=None):
        user = self.get_object()
        return Response({"role_ids": list(user.user_roles.values_list("role_id", flat=True))})

    @extend_schema(
        summary="Replace the roles of a user (takes effect immediately)",
        request=s.UserRolesSerializer,
        responses={200: s.UserRolesSerializer},
    )
    @roles.mapping.put
    @transaction.atomic
    def set_roles(self, request, pk=None):
        user = self.get_object()
        ser = s.UserRolesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        role_ids = set(ser.validated_data["role_ids"])
        roles = list(Role.objects.filter(company=request.company, pk__in=role_ids))
        if len(roles) != len(role_ids):
            raise APIError("validation_error", "Role not found.")
        if any(r.user_type != user.user_type for r in roles):
            raise APIError("validation_error", "Role does not match the user type.")
        before = sorted(user.user_roles.values_list("role__name", flat=True))
        user.user_roles.exclude(role_id__in=role_ids).delete()
        existing = set(user.user_roles.values_list("role_id", flat=True))
        UserRole.objects.bulk_create(
            [
                UserRole(company=request.company, user=user, role=r, assigned_by=request.user)
                for r in roles
                if r.pk not in existing
            ]
        )
        user.bump_perm_version()
        log_event(
            company=request.company,
            actor=request.user,
            action="user.roles_change",
            obj=user,
            changes={"roles": [before, sorted(r.name for r in roles)]},
            request=request,
        )
        return Response({"role_ids": sorted(role_ids)})

    @extend_schema(
        summary="Deactivate a user (cannot log in)", request=None, responses={200: s.UserSerializer}
    )
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            raise APIError("validation_error", "You cannot deactivate yourself.")
        user.is_active = False
        user.save(update_fields=["is_active"])
        self._log("deactivate", user)
        return Response(self.get_serializer(user).data)

    @extend_schema(summary="Re-activate a user", request=None, responses={200: s.UserSerializer})
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        user = self.get_object()
        user.is_active = True
        user.save(update_fields=["is_active"])
        self._log("activate", user)
        return Response(self.get_serializer(user).data)


@extend_schema(tags=["roles"])
class RoleViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Role.objects.all()
    serializer_class = s.RoleSerializer
    module = "settings"
    action_permissions = {"permissions": "read", "set_permissions": "update"}

    def get_queryset(self):
        return super().get_queryset().annotate(user_count=Count("user_roles")).order_by("name")

    def perform_destroy(self, instance):
        if instance.is_system:
            raise APIError("validation_error", "System roles cannot be deleted.")
        if instance.user_roles.exists():
            raise APIError("validation_error", "Remove this role from all users first.")
        super().perform_destroy(instance)

    @extend_schema(
        summary="Permission matrix rows of a role", responses={200: s.RolePermissionsSerializer}
    )
    @action(detail=True, methods=["get"])
    def permissions(self, request, pk=None):
        return Response(s.RolePermissionsSerializer().to_representation(self.get_object()))

    @extend_schema(
        summary="Replace the permissions of a role (takes effect immediately)",
        request=s.RolePermissionsSerializer,
        responses={200: s.RolePermissionsSerializer},
    )
    @permissions.mapping.put
    @transaction.atomic
    def set_permissions(self, request, pk=None):
        role = self.get_object()
        ser = s.RolePermissionsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        items = {i["permission_id"]: i["scope"] for i in ser.validated_data["permissions"]}
        perms = Permission.objects.filter(company=request.company, pk__in=items)
        if perms.count() != len(items):
            raise APIError("validation_error", "Permission not found.")
        before = s.RolePermissionsSerializer().to_representation(role)["permissions"]
        RolePermission.objects.filter(role=role).delete()
        RolePermission.objects.bulk_create(
            [
                RolePermission(company=request.company, role=role, permission=p, scope=items[p.pk])
                for p in perms
            ]
        )
        bump_users_with_role(role.pk)
        after = s.RolePermissionsSerializer().to_representation(role)
        log_event(
            company=request.company,
            actor=request.user,
            action="role.permissions_change",
            obj=role,
            changes={
                "before": [f"{r['module']}.{r['action']}:{r['scope']}" for r in before],
                "after": [
                    f"{r['module']}.{r['action']}:{r['scope']}" for r in after["permissions"]
                ],
            },
            request=request,
        )
        return Response(after)


@extend_schema(tags=["roles"])
class PermissionViewSet(BaseCompanyReadOnlyViewSet):
    queryset = Permission.objects.all()
    serializer_class = s.PermissionSerializer
    module = "settings"


# =========================================================================== messages


@extend_schema(tags=["messages"])
class MessageTemplateViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = MessageTemplate.objects.all()
    serializer_class = s.MessageTemplateSerializer
    module = "messages"
    action_permissions = {"preview": "read"}
    filterset_fields = ["code", "channel", "language", "is_active"]

    @extend_schema(
        summary="Render a template with sample values",
        request=s.TemplatePreviewSerializer,
        responses={200: s.TemplatePreviewSerializer},
    )
    @action(detail=True, methods=["post"])
    def preview(self, request, pk=None):
        template = self.get_object()
        ser = s.TemplatePreviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ctx = {"company": request.company.name, **ser.validated_data["context"]}
        return Response(
            {"subject": render(template.subject, ctx), "body": render(template.body, ctx)}
        )


@extend_schema(tags=["messages"])
class MessageLogViewSet(BaseCompanyReadOnlyViewSet):
    queryset = MessageLog.objects.select_related("template")
    serializer_class = s.MessageLogSerializer
    module = "messages"
    filterset_fields = ["channel", "status", "related_type", "related_id"]


@extend_schema(tags=["messages"])
class MessageSendView(APIView):
    permission_classes = STAFF_MODULE
    module = "messages"
    permission_action = "create"

    @extend_schema(
        summary="Send a template to a user (queued)",
        request=s.MessageSendSerializer,
        responses={202: s.MessageQueuedSerializer},
    )
    def post(self, request):
        ser = s.MessageSendSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        user = User.objects.filter(company=request.company, pk=d["user_id"], is_active=True).first()
        if user is None:
            raise APIError("not_found", "User not found.", 404)
        to = user.email if d["channel"] == "email" else user.phone
        if not to:
            raise APIError("validation_error", f"User has no {d['channel']} address.")
        try:
            find_template(request.company, d["template_code"], d["channel"], d["language"])
        except TemplateNotFound as exc:
            raise APIError("template_not_found", str(exc), 404) from exc
        log = send_message(
            request.company,
            channel=d["channel"],
            to=to,
            template_code=d["template_code"],
            context={"name": user.full_name, **d["context"]},
            language=d["language"],
            related=user,
        )
        return Response(
            {"message_log_id": log.pk, "status": log.status}, status=status.HTTP_202_ACCEPTED
        )


# =========================================================================== notifications


@extend_schema(tags=["notifications"])
class NotificationViewSet(CompanyScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Own notifications only; any logged-in user (staff, client, candidate)."""

    queryset = Notification.objects.all()
    serializer_class = s.NotificationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_read"]

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    @extend_schema(
        summary="Mark one as read", request=None, responses={200: s.NotificationSerializer}
    )
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        note = self.get_object()
        if not note.is_read:
            note.is_read, note.read_at = True, timezone.now()
            note.save(update_fields=["is_read", "read_at", "updated_at"])
        return Response(self.get_serializer(note).data)

    @extend_schema(
        summary="Mark all as read",
        request=None,
        responses={200: inline_serializer("ReadAll", {"updated": serializers.IntegerField()})},
    )
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        updated = (
            self.get_queryset().filter(is_read=False).update(is_read=True, read_at=timezone.now())
        )
        return Response({"updated": updated})


# =========================================================================== audit, consent


@extend_schema(
    tags=["audit"],
    parameters=[
        OpenApiParameter("action", str, required=False),
        OpenApiParameter("object_type", str, required=False),
        OpenApiParameter("object_id", str, required=False),
        OpenApiParameter("actor", int, required=False),
        OpenApiParameter("date_from", str, required=False, description="YYYY-MM-DD"),
        OpenApiParameter("date_to", str, required=False, description="YYYY-MM-DD"),
    ],
)
class AuditLogViewSet(BaseCompanyReadOnlyViewSet):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = s.AuditLogSerializer
    module = "audit"
    scope_owner_field = "actor"
    scope_team_field = "actor__team"

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        for field in ("action", "object_type", "object_id"):
            if p.get(field):
                qs = qs.filter(**{field: p[field]})
        if p.get("actor"):
            qs = qs.filter(actor_id=p["actor"])
        if p.get("date_from"):
            qs = qs.filter(created_at__date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(created_at__date__lte=p["date_to"])
        return qs


@extend_schema(tags=["consents"])
class ConsentViewSet(BaseCompanyReadOnlyViewSet):
    """Staff view of consents (candidates module, read)."""

    queryset = Consent.objects.all()
    serializer_class = s.ConsentSerializer
    module = "candidates"
    filterset_fields = ["user", "kind", "granted"]


@extend_schema(tags=["consents"])
class PortalConsentViewSet(
    CompanyScopedMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Candidate records own consent (data use, recording, proctoring) — DPDP Act 2023."""

    queryset = Consent.objects.all()
    serializer_class = s.ConsentSerializer
    permission_classes = [IsAuthenticated, IsCandidateUser]

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        consent = serializer.save(
            company=self.request.company,
            user=self.request.user,
            ip=client_ip(self.request),
            user_agent=self.request.META.get("HTTP_USER_AGENT", "")[:255],
        )
        log_event(
            company=self.request.company,
            actor=self.request.user,
            action=f"consent.{'granted' if consent.granted else 'refused'}",
            obj=consent,
            changes={"kind": consent.kind, "version": consent.version},
            request=self.request,
        )


# =========================================================================== integrations


@extend_schema(tags=["integrations"])
class IntegrationViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Integration.objects.all()
    serializer_class = s.IntegrationSerializer
    module = "settings"
    action_permissions = {"test": "update"}

    REQUIRED_KEYS = {
        "smtp": ["host", "port", "username", "password"],
        "msg91": ["auth_key", "sender_id"],
        "whatsapp": ["phone_number_id", "access_token", "app_secret", "verify_token"],
        "outlook": ["tenant_id", "client_id", "client_secret"],
        "google": ["credentials_json"],
        "teams": ["tenant_id", "client_id", "client_secret"],
        "azure_openai": ["endpoint", "api_key", "deployment"],
    }

    @extend_schema(
        summary="Check the integration's configuration",
        request=None,
        responses={200: s.IntegrationTestSerializer},
    )
    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """P1 checks that the required keys are present; live connection checks are added by the
        module that uses each integration."""
        integration = self.get_object()
        missing = [
            k
            for k in self.REQUIRED_KEYS.get(integration.kind, [])
            if not (integration.config or {}).get(k)
        ]
        integration.status = "ok" if not missing else "incomplete"
        integration.last_checked_at = timezone.now()
        integration.save(update_fields=["status", "last_checked_at", "updated_at"])
        message = (
            "All required settings are present."
            if not missing
            else ("Missing: " + ", ".join(missing))
        )
        return Response({"status": integration.status, "message": message})
