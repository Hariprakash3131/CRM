import logging

from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


def check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True
    except Exception:  # noqa: BLE001 - any failure means "down"
        logger.exception("Health check: database unavailable")
        return False


def check_cache() -> bool:
    try:
        cache.set("health:ping", "pong", timeout=5)
        return cache.get("health:ping") == "pong"
    except Exception:  # noqa: BLE001
        logger.exception("Health check: cache/redis unavailable")
        return False


HealthResponse = inline_serializer(
    name="HealthResponse",
    fields={
        "status": serializers.ChoiceField(choices=["ok", "degraded"]),
        "checks": inline_serializer(
            name="HealthChecks",
            fields={"database": serializers.BooleanField(), "cache": serializers.BooleanField()},
        ),
    },
)


class HealthView(APIView):
    """Public liveness/readiness probe. Exposes no data beyond up/down flags."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["platform"],
        summary="Service health",
        responses={200: HealthResponse, 503: HealthResponse},
    )
    def get(self, request: Request) -> Response:
        checks = {"database": check_database(), "cache": check_cache()}
        healthy = all(checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=200 if healthy else 503,
        )
