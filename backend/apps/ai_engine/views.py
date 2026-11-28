"""Read-only AI endpoints. There is deliberately no endpoint that calls the model directly:
modules call apps.ai_engine.service from their own services."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.ai_engine.models import AIResult, AIUsageDaily
from apps.ai_engine.serializers import AIResultSerializer, AIUsageDailySerializer
from common.permissions import HasModulePermission, IsStaffUser
from common.viewsets import CompanyScopedMixin


@extend_schema(tags=["ai"])
class AIResultViewSet(CompanyScopedMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """One AI result with its score, reason, evidence, model and prompt version (rule 3)."""

    queryset = AIResult.objects.all()
    serializer_class = AIResultSerializer
    permission_classes = [IsAuthenticated, IsStaffUser, HasModulePermission]
    module = "screening"


@extend_schema(
    tags=["ai"],
    parameters=[
        OpenApiParameter("date_from", str, required=False, description="YYYY-MM-DD"),
        OpenApiParameter("date_to", str, required=False, description="YYYY-MM-DD"),
        OpenApiParameter("function", str, required=False),
    ],
)
class AIUsageViewSet(CompanyScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """AI calls, tokens and cost (₹) per day and function for this company."""

    queryset = AIUsageDaily.objects.order_by("-date", "function")
    serializer_class = AIUsageDailySerializer
    permission_classes = [IsAuthenticated, IsStaffUser, HasModulePermission]
    module = "settings"

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("date_from"):
            qs = qs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(date__lte=p["date_to"])
        if p.get("function"):
            qs = qs.filter(function=p["function"])
        return qs
