from django.urls import path

from apps.analytics import views as v

# Build guide Part D · Analytics. Export uses ?file=xlsx|pdf ("format" is reserved by DRF).
urlpatterns = [
    path("reports/overview/", v.SummaryView.as_view(), name="reports-overview"),
    path("reports/funnel/", v.FunnelView.as_view(), name="reports-funnel"),
    path("reports/time-to-hire/", v.TimeToHireView.as_view(), name="reports-time-to-hire"),
    path("reports/cost-per-hire/", v.CostPerHireView.as_view(), name="reports-cost-per-hire"),
    path("reports/sources/", v.SourcesView.as_view(), name="reports-sources"),
    path("reports/recruiters/", v.RecruitersView.as_view(), name="reports-recruiters"),
    path("reports/integrity/", v.IntegrityView.as_view(), name="reports-integrity"),
    path("reports/forecast/", v.ForecastView.as_view(), name="reports-forecast"),
    path("reports/drop-off-risk/", v.DropOffRiskView.as_view(), name="reports-drop-off-risk"),
    path("reports/<str:name>/export/", v.ExportView.as_view(), name="reports-export"),
]
