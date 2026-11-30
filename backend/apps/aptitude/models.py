"""M4 Aptitude test and proctoring (build guide Part C · M4). Brief §6.2.

The 3-strike rule, integrity score and pass/fail are decided on the server (rule 6): the browser
only reports events; these tables hold the authoritative counters.
"""

from django.db import models

from common.models import CompanyScopedModel
from common.statuses import ViolationKind

USER = "platform.User"


class Difficulty(models.TextChoices):
    EASY = "easy", "Easy"
    MEDIUM = "medium", "Medium"
    HARD = "hard", "Hard"


class QuestionKind(models.TextChoices):
    MCQ_SINGLE = "mcq_single", "Multiple choice (one answer)"
    MCQ_MULTI = "mcq_multi", "Multiple choice (several answers)"
    NUMERIC = "numeric", "Numeric answer"


class Question(CompanyScopedModel):
    topic = models.CharField(max_length=60, help_text="e.g. quantitative, logical, verbal")
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices)
    kind = models.CharField(
        max_length=12, choices=QuestionKind.choices, default=QuestionKind.MCQ_SINGLE
    )
    text = models.TextField()
    options = models.JSONField(default=list, blank=True, help_text='["A text", "B text", ...]')
    answer = models.JSONField(help_text="Index list for MCQ, number for numeric")
    marks = models.PositiveSmallIntegerField(default=1)
    explanation = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "question_bank"
        indexes = [
            models.Index(fields=["company", "difficulty", "topic"], name="ix_question_pick"),
        ]


class AptitudeTest(CompanyScopedModel):
    name = models.CharField(max_length=160)
    job = models.ForeignKey(
        "jobs.Job", null=True, blank=True, on_delete=models.SET_NULL, related_name="aptitude_tests"
    )
    duration_min = models.PositiveSmallIntegerField(default=30)
    counts_by_difficulty = models.JSONField(help_text='{"easy": 4, "medium": 4, "hard": 2}')
    topics = models.JSONField(default=list, blank=True)
    pass_percent = models.PositiveSmallIntegerField(default=50, help_text="Brief: above 50%")
    validity_hours = models.PositiveSmallIntegerField(default=72, help_text="Invite link validity")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "tests"

    def __str__(self) -> str:
        return self.name


class TestInvite(CompanyScopedModel):
    __test__ = False  # not a pytest test class
    test = models.ForeignKey(AptitudeTest, on_delete=models.PROTECT, related_name="invites")
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="test_invites"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "test_invites"


class AttemptStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Not started"
    PRECHECK = "precheck", "Pre-check"
    IN_PROGRESS = "in_progress", "In progress"
    FROZEN = "frozen", "Frozen (3rd violation)"
    TERMINATED = "terminated", "Terminated (3rd violation)"
    SUBMITTED = "submitted", "Submitted"
    EXPIRED = "expired", "Expired"


class ReviewStatus(models.TextChoices):
    NOT_REQUIRED = "not_required", "Not required"
    PENDING = "pending", "Pending recruiter review"
    VALID = "valid", "Valid"
    MALPRACTICE = "malpractice", "Malpractice"


class TestAttempt(CompanyScopedModel):
    __test__ = False  # not a pytest test class
    invite = models.OneToOneField(TestInvite, on_delete=models.CASCADE, related_name="attempt")
    status = models.CharField(
        max_length=12, choices=AttemptStatus.choices, default=AttemptStatus.NOT_STARTED
    )
    started_at = models.DateTimeField(null=True, blank=True)
    deadline_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    remaining_seconds = models.PositiveIntegerField(
        null=True, blank=True, help_text="Time left when frozen (a recruiter may let them resume)"
    )
    strikes = models.PositiveSmallIntegerField(default=0)
    integrity_score = models.SmallIntegerField(default=100, help_text="100 minus violation points")
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    max_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    review_status = models.CharField(
        max_length=12, choices=ReviewStatus.choices, default=ReviewStatus.NOT_REQUIRED
    )
    reviewed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    review_reason = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "test_attempts"
        indexes = [
            models.Index(fields=["company", "review_status"], name="ix_attempt_review"),
            models.Index(fields=["company", "status"], name="ix_attempt_status"),
            models.Index(fields=["status", "deadline_at"], name="ix_attempt_deadline"),
        ]


class AttemptQuestion(CompanyScopedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.CASCADE, related_name="questions")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    order = models.PositiveSmallIntegerField()
    option_order = models.JSONField(default=list, blank=True, help_text="Shuffled option order")

    class Meta:
        db_table = "attempt_questions"
        ordering = ["attempt", "order"]
        constraints = [
            models.UniqueConstraint(fields=["attempt", "order"], name="uq_attempt_q_order"),
            models.UniqueConstraint(fields=["attempt", "question"], name="uq_attempt_q"),
        ]


class Answer(CompanyScopedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    answer = models.JSONField(null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    marks_awarded = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    time_ms = models.PositiveIntegerField(default=0)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "answers"
        constraints = [
            models.UniqueConstraint(fields=["attempt", "question"], name="uq_answer_attempt_q"),
        ]


class Violation(CompanyScopedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.CASCADE, related_name="violations")
    kind = models.CharField(max_length=25, choices=ViolationKind.choices)
    points = models.PositiveSmallIntegerField()
    strike_no = models.PositiveSmallIntegerField(help_text="1 warning, 2 final warning, 3 freeze")
    occurred_at = models.DateTimeField()
    clip_path = models.CharField(max_length=500, blank=True, help_text="10-second clip")
    screenshot_path = models.CharField(max_length=500, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    clip_deleted_at = models.DateTimeField(null=True, blank=True, help_text="Retention job")

    class Meta:
        db_table = "violations"
        ordering = ["occurred_at"]
        indexes = [
            models.Index(fields=["company", "attempt"], name="ix_violation_attempt"),
            models.Index(fields=["clip_deleted_at", "occurred_at"], name="ix_violation_retention"),
        ]


class PrecheckResult(CompanyScopedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.CASCADE, related_name="precheck")
    camera = models.BooleanField(default=False)
    microphone = models.BooleanField(default=False)
    screen_share = models.BooleanField(default=False)
    fullscreen = models.BooleanField(default=False)
    id_photo_path = models.CharField(max_length=500, blank=True)
    id_match_score = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True)
    passed = models.BooleanField(default=False)

    class Meta:
        db_table = "precheck_results"
