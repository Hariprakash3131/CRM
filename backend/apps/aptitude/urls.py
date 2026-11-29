from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.aptitude import views as v

router = SimpleRouter(trailing_slash=True)
router.register("questions", v.QuestionViewSet, basename="question")
router.register("tests", v.AptitudeTestViewSet, basename="aptitude-test")
router.register("attempts", v.AttemptViewSet, basename="attempt")
router.register("proctoring/review-queue", v.ReviewQueueViewSet, basename="review-queue")

P = "portal/tests/<str:token>/"
A = "portal/attempts/<int:pk>/"
urlpatterns = [
    path(P, v.PortalTestView.as_view(), name="portal-test"),
    path(f"{P}precheck/", v.PortalPrecheckView.as_view(), name="portal-test-precheck"),
    path(f"{P}consent/", v.PortalConsentView.as_view(), name="portal-test-consent"),
    path(f"{P}start/", v.PortalStartView.as_view(), name="portal-test-start"),
    path(A, v.PortalAttemptView.as_view(), name="portal-attempt"),
    path(f"{A}answers/", v.PortalAnswerView.as_view(), name="portal-attempt-answers"),
    path(f"{A}violations/", v.PortalViolationView.as_view(), name="portal-attempt-violations"),
    path(f"{A}clip-url/", v.PortalUploadUrlView.as_view(), name="portal-attempt-clip-url"),
    path(f"{A}submit/", v.PortalSubmitView.as_view(), name="portal-attempt-submit"),
    path("", include(router.urls)),
]
