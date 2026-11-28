from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.candidates import views as v

router = SimpleRouter(trailing_slash=True)
router.register("candidates", v.CandidateViewSet, basename="candidate")
router.register("screening-results", v.ScreeningResultViewSet, basename="screening-result")
router.register("cv-flags", v.CvFlagViewSet, basename="cv-flag")
router.register("talent-pool", v.TalentPoolViewSet, basename="talent-pool")

urlpatterns = [path("", include(router.urls))]
