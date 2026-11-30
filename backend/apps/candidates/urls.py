from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.candidates import privacy_views as pv
from apps.candidates import views as v

router = SimpleRouter(trailing_slash=True)
router.register("candidates", v.CandidateViewSet, basename="candidate")
router.register("screening-results", v.ScreeningResultViewSet, basename="screening-result")
router.register("cv-flags", v.CvFlagViewSet, basename="cv-flag")
router.register("talent-pool", v.TalentPoolViewSet, basename="talent-pool")
router.register("data-requests", pv.DataRequestViewSet, basename="data-request")

urlpatterns = [
    path("portal/data-requests/", pv.PortalDataRequestsView.as_view(), name="portal-data-requests"),
    path(
        "portal/data-requests/<int:pk>/download/",
        pv.PortalDataDownloadView.as_view(),
        name="portal-data-download",
    ),
    path("portal/data-export/", pv.PortalDataExportView.as_view(), name="portal-data-export"),
    path("portal/data-deletion/", pv.PortalDataDeletionView.as_view(), name="portal-data-deletion"),
    path("", include(router.urls)),
]
