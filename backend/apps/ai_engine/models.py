"""AI engine tables (build guide Part C · AI). Only ai_engine/service.py writes these (rule 3)."""

from django.db import models

from common.models import CompanyScopedModel


class AIFunction(models.TextChoices):
    PARSE_RESUME = "parse_resume", "Parse resume"
    MATCH_JOB = "match_job", "Match job"
    GENERATE_QUESTIONS = "generate_questions", "Generate interview questions"
    SCORE_ANSWER = "score_answer", "Score answer"
    CHAT_REPLY = "chat_reply", "Chatbot reply"
    HIRE_CONFIDENCE = "hire_confidence", "Hire Confidence"
    EVALUATE_CODE = "evaluate_code", "Round 2 evaluation"
    EMBED = "embed", "Embeddings"


class AIResultStatus(models.TextChoices):
    OK = "ok", "OK"
    INVALID = "invalid", "Invalid output"
    ERROR = "error", "Error"


class AIResult(CompanyScopedModel):
    """Every AI call: score, reason, evidence, model, prompt version, tokens, cost, time."""

    function = models.CharField(max_length=30, choices=AIFunction.choices)
    object_type = models.CharField(max_length=60, blank=True)
    object_id = models.BigIntegerField(null=True, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    reason = models.TextField(blank=True)
    evidence = models.JSONField(default=list, blank=True)
    output = models.JSONField(default=dict, blank=True)
    model = models.CharField(max_length=80)
    prompt_version = models.CharField(max_length=40)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_inr = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=10, choices=AIResultStatus.choices, default=AIResultStatus.OK
    )
    error = models.TextField(blank=True)

    class Meta:
        db_table = "ai_results"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["company", "function", "created_at"], name="ix_ai_company_fn_time"
            ),
            models.Index(fields=["company", "object_type", "object_id"], name="ix_ai_object"),
        ]


class AIUsageDaily(CompanyScopedModel):
    date = models.DateField()
    function = models.CharField(max_length=30, choices=AIFunction.choices)
    calls = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveBigIntegerField(default=0)
    output_tokens = models.PositiveBigIntegerField(default=0)
    cost_inr = models.DecimalField(max_digits=12, decimal_places=4, default=0)

    class Meta:
        db_table = "ai_usage_daily"
        constraints = [
            models.UniqueConstraint(fields=["company", "date", "function"], name="uq_ai_usage_day"),
        ]


class SkillEmbedding(CompanyScopedModel):
    skill_norm = models.CharField(max_length=80)
    model = models.CharField(max_length=80)
    vector = models.JSONField()

    class Meta:
        db_table = "skill_embeddings"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "skill_norm", "model"], name="uq_skill_embedding"
            ),
        ]
