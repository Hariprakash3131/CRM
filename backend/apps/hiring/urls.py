from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.hiring import views as v

router = SimpleRouter(trailing_slash=True)
router.register("clients", v.ClientViewSet, basename="client")
router.register("job-requests", v.JobRequestViewSet, basename="job-request")
router.register("hr-feedback", v.HRFeedbackViewSet, basename="hr-feedback")
router.register("offer-templates", v.OfferTemplateViewSet, basename="offer-template")
router.register("offers", v.OfferViewSet, basename="offer")
router.register("onboarding/documents", v.OnboardingDocumentViewSet, basename="onboarding-doc")
router.register("joinings", v.JoiningViewSet, basename="joining")

urlpatterns = [
    path("applications/<int:pk>/share/", v.ShareView.as_view(), name="application-share"),
    path(
        "candidates/<int:pk>/hire-confidence/",
        v.HireConfidenceView.as_view(),
        name="hire-confidence",
    ),
    path("interviews/<int:pk>/meeting-link/", v.MeetingLinkView.as_view(), name="meeting-link"),
    path(
        "onboarding/<int:application_id>/documents/",
        v.OnboardingDocumentsView.as_view(),
        name="onboarding-documents",
    ),
    path("joinings/<int:pk>/", v.JoiningUpdateView.as_view(), name="joining-detail-update"),
    # client portal
    path("client/jobs/", v.ClientJobsView.as_view(), name="client-jobs"),
    path(
        "client/jobs/<int:pk>/approve/", v.ClientJobApproveView.as_view(), name="client-job-approve"
    ),
    path("client/candidates/", v.ClientCandidatesView.as_view(), name="client-candidates"),
    path(
        "client/candidates/<int:pk>/",
        v.ClientCandidateDetailView.as_view(),
        name="client-candidate",
    ),
    path(
        "client/candidates/<int:pk>/decision/",
        v.ClientDecisionView.as_view(),
        name="client-decision",
    ),
    path("client/offers/", v.ClientOffersView.as_view(), name="client-offers"),
    path("client/job-requests/", v.ClientJobRequestsView.as_view(), name="client-job-requests"),
    # candidate portal
    path("portal/offers/", v.PortalOffersView.as_view(), name="portal-offers"),
    path("portal/offers/<int:pk>/", v.PortalOfferDetailView.as_view(), name="portal-offer"),
    path("portal/offers/<int:pk>/code/", v.PortalOfferCodeView.as_view(), name="portal-offer-code"),
    path(
        "portal/offers/<int:pk>/accept/",
        v.PortalOfferAcceptView.as_view(),
        name="portal-offer-accept",
    ),
    path(
        "portal/offers/<int:pk>/decline/",
        v.PortalOfferDeclineView.as_view(),
        name="portal-offer-decline",
    ),
    path("portal/onboarding/documents/", v.PortalDocumentsView.as_view(), name="portal-documents"),
    path(
        "portal/onboarding/documents/<int:pk>/upload-url/",
        v.PortalDocumentUploadUrlView.as_view(),
        name="portal-document-upload-url",
    ),
    path("", include(router.urls)),
]
