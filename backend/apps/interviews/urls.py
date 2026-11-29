from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.interviews import views as v

router = SimpleRouter(trailing_slash=True)
router.register("availability", v.AvailabilityViewSet, basename="availability")
router.register("slots", v.SlotViewSet, basename="slot")
router.register("interviews", v.InterviewViewSet, basename="interview")
router.register("recordings", v.RecordingViewSet, basename="recording")

AI = "portal/ai-interview/<int:pk>/"
urlpatterns = [
    path("speech/token/", v.SpeechTokenView.as_view(), name="speech-token"),
    path("portal/interviews/", v.PortalInterviewListView.as_view(), name="portal-interviews"),
    path("portal/slots/", v.PortalSlotsView.as_view(), name="portal-slots"),
    path("portal/interviews/<int:pk>/book/", v.PortalBookView.as_view(), name="portal-book"),
    path(
        "portal/interviews/<int:pk>/reschedule/",
        v.PortalRescheduleView.as_view(),
        name="portal-reschedule",
    ),
    path(AI, v.AIInterviewView.as_view(), name="ai-interview"),
    path(f"{AI}start/", v.AIInterviewStartView.as_view(), name="ai-interview-start"),
    path(f"{AI}answer/", v.AIInterviewAnswerView.as_view(), name="ai-interview-answer"),
    path(f"{AI}finish/", v.AIInterviewFinishView.as_view(), name="ai-interview-finish"),
    path(f"{AI}recording-url/", v.AIRecordingUrlView.as_view(), name="ai-recording-url"),
    path(f"{AI}recording/", v.AIRecordingSaveView.as_view(), name="ai-recording"),
    path("", include(router.urls)),
]
