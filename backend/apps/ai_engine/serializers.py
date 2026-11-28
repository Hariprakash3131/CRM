from rest_framework import serializers

from apps.ai_engine.models import AIResult, AIUsageDaily


class AIResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIResult
        fields = [
            "id",
            "function",
            "object_type",
            "object_id",
            "score",
            "reason",
            "evidence",
            "output",
            "model",
            "prompt_version",
            "input_tokens",
            "output_tokens",
            "cost_inr",
            "latency_ms",
            "status",
            "error",
            "created_at",
        ]
        read_only_fields = fields


class AIUsageDailySerializer(serializers.ModelSerializer):
    class Meta:
        model = AIUsageDaily
        fields = ["date", "function", "calls", "input_tokens", "output_tokens", "cost_inr"]
        read_only_fields = fields
