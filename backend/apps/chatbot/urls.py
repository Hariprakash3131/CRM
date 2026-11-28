from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.chatbot import views as v

router = SimpleRouter(trailing_slash=True)
router.register("chat/handovers", v.HandoverViewSet, basename="chat-handover")

urlpatterns = [
    path("chat/sessions/", v.ChatStartView.as_view(), name="chat-start"),
    path("chat/sessions/<int:pk>/messages/", v.ChatMessagesView.as_view(), name="chat-messages"),
    path("chat/sessions/<int:pk>/language/", v.ChatLanguageView.as_view(), name="chat-language"),
    path("webhooks/whatsapp/", v.WhatsAppWebhookView.as_view(), name="whatsapp-webhook"),
    path("", include(router.urls)),
]
