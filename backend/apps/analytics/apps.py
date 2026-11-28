from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    name = "apps.analytics"
    label = "analytics"
    verbose_name = "Dashboards and reporting views"
    default_auto_field = "django.db.models.BigAutoField"
