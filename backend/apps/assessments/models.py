"""M6 Round 2: coding and practical tests (build guide Part C · M6). Brief §6.3."""

from django.db import models

from common.models import CompanyScopedModel


class AssessmentRole(models.TextChoices):
    FRONTEND = "frontend", "Frontend"
    BACKEND = "backend", "Backend"
    FULL_STACK = "full_stack", "Full Stack"
    PYTHON = "python", "Python"
    JAVA = "java", "Java"
    DATA_ANALYTICS = "data_analytics", "Data Analytics"
    AI_ML = "ai_ml", "AI / ML"
    CLOUD = "cloud", "Cloud"
    TESTING = "testing", "Testing"
    OTHER = "other", "Other"


class Assessment(CompanyScopedModel):
    role = models.CharField(max_length=20, choices=AssessmentRole.choices)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    duration_min = models.PositiveSmallIntegerField(default=60)
    pass_percent = models.PositiveSmallIntegerField(default=60, help_text="Brief: 60% → Pass")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "assessments"
        indexes = [models.Index(fields=["company", "role"], name="ix_assessment_role")]

    def __str__(self) -> str:
        return self.title


class TaskKind(models.TextChoices):
    CODING = "coding", "Coding (auto test cases)"
    DEBUGGING = "debugging", "Debugging"
    REALTIME = "realtime", "Real-time problem"
    PROJECT = "project", "Small project task"


class CodingProblem(CompanyScopedModel):
    """One task of an assessment (coding, debugging, real-time problem or project)."""

    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="problems")
    kind = models.CharField(max_length=10, choices=TaskKind.choices, default=TaskKind.CODING)
    title = models.CharField(max_length=200)
    statement = models.TextField()
    starter_code = models.JSONField(default=dict, blank=True, help_text='{"71": "def solve()..."}')
    allowed_languages = models.JSONField(default=list, blank=True, help_text="Judge0 language ids")
    order = models.PositiveSmallIntegerField(default=1)
    weight = models.PositiveSmallIntegerField(default=1)
    max_score = models.PositiveSmallIntegerField(default=100)
    time_limit_s = models.DecimalField(max_digits=4, decimal_places=1, default=2)
    memory_limit_kb = models.PositiveIntegerField(default=128000)
    rubric = models.JSONField(
        default=list,
        blank=True,
        help_text="Expected points for AI-scored tasks (real-time, project)",
    )

    class Meta:
        db_table = "coding_problems"
        ordering = ["assessment", "order"]


class TestCase(CompanyScopedModel):
    __test__ = False  # not a pytest test class

    problem = models.ForeignKey(CodingProblem, on_delete=models.CASCADE, related_name="test_cases")
    input = models.TextField(blank=True)
    expected_output = models.TextField()
    is_hidden = models.BooleanField(
        default=False, help_text="Hidden cases are never sent to the browser"
    )
    weight = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = "test_cases"
        ordering = ["problem", "order"]


class AssessmentAttemptStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Not started"
    IN_PROGRESS = "in_progress", "In progress"
    SUBMITTED = "submitted", "Submitted"
    EXPIRED = "expired", "Expired"


class AssessmentAttempt(CompanyScopedModel):
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="assessment_attempts"
    )
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT, related_name="attempts")
    status = models.CharField(
        max_length=12,
        choices=AssessmentAttemptStatus.choices,
        default=AssessmentAttemptStatus.NOT_STARTED,
    )
    started_at = models.DateTimeField(null=True, blank=True)
    deadline_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    review_status = models.CharField(
        max_length=12,
        choices=[
            ("not_required", "Not required"),
            ("pending", "Pending review"),
            ("pass", "Passed by reviewer"),
            ("fail", "Failed by reviewer"),
        ],
        default="not_required",
    )
    reviewed_by = models.ForeignKey(
        "platform.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    review_reason = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "assessment_attempts"
        indexes = [
            models.Index(fields=["company", "status"], name="ix_asm_attempt_status"),
            models.Index(fields=["status", "deadline_at"], name="ix_asm_attempt_deadline"),
        ]


class SubmissionStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    DONE = "done", "Done"
    ERROR = "error", "Error"


class Submission(CompanyScopedModel):
    attempt = models.ForeignKey(
        AssessmentAttempt, on_delete=models.CASCADE, related_name="submissions"
    )
    problem = models.ForeignKey(CodingProblem, on_delete=models.PROTECT, related_name="submissions")
    language_id = models.PositiveSmallIntegerField(help_text="Judge0 language id")
    code = models.TextField()
    code_hash = models.CharField(max_length=64, db_index=True)
    is_final = models.BooleanField(default=False, help_text="False = Run, True = Submit")
    status = models.CharField(
        max_length=8, choices=SubmissionStatus.choices, default=SubmissionStatus.QUEUED
    )
    passed = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    results = models.JSONField(default=list, blank=True)
    judge0_tokens = models.JSONField(default=list, blank=True)
    error = models.TextField(blank=True)
    file_path = models.CharField(max_length=500, blank=True, help_text="Project task upload")
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "submissions"
        ordering = ["-created_at"]


class CodeIntegrityEvent(CompanyScopedModel):
    class Kind(models.TextChoices):
        COPY = "copy", "Copy"
        PASTE = "paste", "Paste"
        TAB_SWITCH = "tab_switch", "Tab switch"
        FULLSCREEN_EXIT = "fullscreen_exit", "Left full screen"

    attempt = models.ForeignKey(
        AssessmentAttempt, on_delete=models.CASCADE, related_name="integrity_events"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    occurred_at = models.DateTimeField()
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "code_integrity_events"


class PlagiarismMatch(CompanyScopedModel):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="plagiarism")
    other_submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="+")
    similarity = models.DecimalField(max_digits=4, decimal_places=3)
    flagged = models.BooleanField(default=False)

    class Meta:
        db_table = "plagiarism_matches"


class Round2Report(CompanyScopedModel):
    attempt = models.OneToOneField(
        AssessmentAttempt, on_delete=models.CASCADE, related_name="report"
    )
    score = models.DecimalField(max_digits=6, decimal_places=2)
    passed = models.BooleanField()
    summary = models.TextField()
    details = models.JSONField(default=dict)
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    pdf_path = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "round2_reports"
