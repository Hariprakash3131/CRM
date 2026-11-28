from rest_framework.routers import SimpleRouter

from apps.ai_engine import views

router = SimpleRouter(trailing_slash=True)
router.register("ai/results", views.AIResultViewSet, basename="ai-result")
router.register("ai/usage", views.AIUsageViewSet, basename="ai-usage")

urlpatterns = router.urls
