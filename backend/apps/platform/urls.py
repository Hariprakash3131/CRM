from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.platform import views as v

router = SimpleRouter(trailing_slash=True)
router.register("users", v.UserViewSet, basename="user")
router.register("teams", v.TeamViewSet, basename="team")
router.register("roles", v.RoleViewSet, basename="role")
router.register("permissions", v.PermissionViewSet, basename="permission")
router.register("message-templates", v.MessageTemplateViewSet, basename="message-template")
router.register("message-logs", v.MessageLogViewSet, basename="message-log")
router.register("notifications", v.NotificationViewSet, basename="notification")
router.register("audit-logs", v.AuditLogViewSet, basename="audit-log")
router.register("consents", v.ConsentViewSet, basename="consent")
router.register("portal/consents", v.PortalConsentViewSet, basename="portal-consent")
router.register("integrations", v.IntegrationViewSet, basename="integration")

urlpatterns = [
    path("auth/login/", v.LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", v.RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", v.LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", v.MeView.as_view(), name="auth-me"),
    path("auth/otp/request/", v.OtpRequestView.as_view(), name="auth-otp-request"),
    path("auth/otp/verify/", v.OtpVerifyView.as_view(), name="auth-otp-verify"),
    path("auth/password/change/", v.PasswordChangeView.as_view(), name="auth-password-change"),
    path("company/", v.CompanyView.as_view(), name="company"),
    path("company/settings/", v.CompanySettingsView.as_view(), name="company-settings"),
    path("subscription/", v.SubscriptionView.as_view(), name="subscription"),
    path("marketplace/webhook/", v.MarketplaceWebhookView.as_view(), name="marketplace-webhook"),
    path("messages/send/", v.MessageSendView.as_view(), name="messages-send"),
    path("", include(router.urls)),
]
