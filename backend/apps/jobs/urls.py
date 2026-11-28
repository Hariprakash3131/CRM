from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.jobs import public_views as pub
from apps.jobs import views as v

router = SimpleRouter(trailing_slash=True)
router.register("jobs", v.JobViewSet, basename="job")
router.register("sources", v.SourceViewSet, basename="source")
router.register("applications", v.ApplicationViewSet, basename="application")
router.register("bulk-uploads", v.BulkUploadViewSet, basename="bulk-upload")
router.register("job-feeds", v.JobFeedViewSet, basename="job-feed")
router.register("hiring-costs", v.HiringCostViewSet, basename="hiring-cost")

urlpatterns = [
    path("public/<slug:company>/jobs/", pub.PublicJobListView.as_view(), name="public-jobs"),
    path(
        "public/<slug:company>/jobs/<slug:slug>/",
        pub.PublicJobDetailView.as_view(),
        name="public-job",
    ),
    path(
        "public/<slug:company>/jobs/<slug:slug>/apply/",
        pub.PublicApplyView.as_view(),
        name="public-apply",
    ),
    path("public/<slug:company>/feed.xml", pub.PublicFeedXmlView.as_view(), name="public-feed-xml"),
    path(
        "public/<slug:company>/feed.json", pub.PublicFeedJsonView.as_view(), name="public-feed-json"
    ),
    path("", include(router.urls)),
]
