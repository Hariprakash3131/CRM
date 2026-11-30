from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from common.files import LocalFileView
from common.views import HealthView

# Every module adds its routes here (one include per app) as the phases land.
api_v1 = [
    path("health/", HealthView.as_view(), name="health"),
    path("", include("apps.platform.urls")),
    path("", include("apps.ai_engine.urls")),
    path("", include("apps.jobs.urls")),
    path("", include("apps.candidates.urls")),
    path("", include("apps.chatbot.urls")),
    path("", include("apps.aptitude.urls")),
    path("", include("apps.interviews.urls")),
    path("", include("apps.assessments.urls")),
    path("", include("apps.hiring.urls")),
    path("", include("apps.analytics.urls")),
    path("files/local/<str:token>/", LocalFileView.as_view(), name="local-file"),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
