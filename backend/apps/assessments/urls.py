from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.assessments import views as v

router = SimpleRouter(trailing_slash=True)
router.register("assessments", v.AssessmentViewSet, basename="assessment")
router.register("coding-problems", v.CodingProblemViewSet, basename="coding-problem")
router.register("round2", v.Round2ViewSet, basename="round2")

R = "portal/round2/<int:pk>/"
urlpatterns = [
    path(
        "submissions/<int:pk>/plagiarism/",
        v.SubmissionPlagiarismView.as_view(),
        name="submission-plagiarism",
    ),
    path("portal/round2/", v.PortalRound2ListView.as_view(), name="portal-round2-list"),
    path(R, v.PortalRound2View.as_view(), name="portal-round2"),
    path(f"{R}start/", v.PortalRound2StartView.as_view(), name="portal-round2-start"),
    path(f"{R}events/", v.PortalRound2EventsView.as_view(), name="portal-round2-events"),
    path(f"{R}finish/", v.PortalRound2FinishView.as_view(), name="portal-round2-finish"),
    path(f"{R}upload-url/", v.PortalRound2UploadView.as_view(), name="portal-round2-upload"),
    path("portal/submissions/run/", v.PortalRunView.as_view(), name="portal-run"),
    path("portal/submissions/submit/", v.PortalSubmitView.as_view(), name="portal-submit"),
    path(
        "portal/submissions/<int:pk>/", v.PortalSubmissionView.as_view(), name="portal-submission"
    ),
    path("", include(router.urls)),
]
