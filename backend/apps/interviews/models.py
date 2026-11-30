"""M5 Scheduling and AI interview (build guide Part C · M5). Brief §6.3."""

from django.db import models

from common.models import CompanyScopedModel

USER = "platform.User"


class InterviewRound(models.TextChoices):
    ROUND1 = "round1", "Round 1 – AI interview"
    ROUND2 = "round2", "Round 2 – coding / practical"
    HR = "hr", "HR interview"


class InterviewKind(models.TextChoices):
    AI = "ai", "AI (voice / video)"
    HUMAN = "human", "Human (Teams / Meet)"


class InterviewStatus(models.TextChoices):
    PENDING_SLOT = "pending_slot", "Waiting for slot"
    SCHEDULED = "scheduled", "Scheduled"
    RESCHEDULED = "rescheduled", "Rescheduled"
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"
    NO_SHOW = "no_show", "No-show"
    CANCELLED = "cancelled", "Cancelled"


class PassFail(models.TextChoices):
    PASS = "pass", "Pass"
    FAIL = "fail", "Fail"


class InterviewerAvailability(CompanyScopedModel):
    interviewer = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="availability")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()

    class Meta:
        db_table = "interviewer_availability"
        indexes = [models.Index(fields=["company", "interviewer", "start_at"], name="ix_avail")]


class InterviewSlot(CompanyScopedModel):
    round = models.CharField(max_length=8, choices=InterviewRound.choices)
    interviewer = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Empty for AI rounds",
    )
    job = models.ForeignKey("jobs.Job", null=True, blank=True, on_delete=models.CASCADE)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    is_booked = models.BooleanField(default=False)

    class Meta:
        db_table = "interview_slots"
        ordering = ["start_at"]
        indexes = [
            models.Index(fields=["company", "round", "is_booked", "start_at"], name="ix_slot_free"),
        ]


class Interview(CompanyScopedModel):
    application = models.ForeignKey(
        "jobs.Application", on_delete=models.CASCADE, related_name="interviews"
    )
    round = models.CharField(max_length=8, choices=InterviewRound.choices)
    kind = models.CharField(max_length=6, choices=InterviewKind.choices)
    status = models.CharField(
        max_length=14, choices=InterviewStatus.choices, default=InterviewStatus.PENDING_SLOT
    )
    slot = models.ForeignKey(InterviewSlot, null=True, blank=True, on_delete=models.SET_NULL)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    duration_min = models.PositiveSmallIntegerField(default=30)
    interviewer = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_interviews"
    )
    meeting_link = models.URLField(blank=True)
    reschedule_count = models.PositiveSmallIntegerField(default=0, help_text="Brief: max 1")
    no_show_count = models.PositiveSmallIntegerField(default=0)
    reminder_sent_at = models.DateTimeField(null=True, blank=True, help_text="24-hour reminder")
    reminder_1h_sent_at = models.DateTimeField(null=True, blank=True)
    calendar_provider = models.CharField(
        max_length=10, blank=True, help_text="outlook / google (event in the company calendar)"
    )
    calendar_event_id = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    result = models.CharField(max_length=4, choices=PassFail.choices, blank=True)
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "interviews"
        ordering = ["scheduled_at"]
        indexes = [
            models.Index(fields=["company", "status", "scheduled_at"], name="ix_interview_status"),
            models.Index(fields=["company", "interviewer"], name="ix_interview_interviewer"),
            models.Index(fields=["company", "round"], name="ix_interview_round"),
            # beat jobs (reminders, no-shows) scan all companies by status + time
            models.Index(fields=["status", "scheduled_at"], name="ix_interview_beat"),
        ]


class AIInterviewQuestion(CompanyScopedModel):
    class Source(models.TextChoices):
        JOB = "job", "From the job"
        CV = "cv", "From the CV"
        FOLLOW_UP = "follow_up", "Follow-up on a weak answer"

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="ai_questions")
    order = models.PositiveSmallIntegerField()
    text = models.TextField()
    topic = models.CharField(max_length=80, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices)
    expected_points = models.JSONField(default=list, blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="follow_ups"
    )
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "ai_interview_questions"
        ordering = ["interview", "order"]


class AIInterviewAnswer(CompanyScopedModel):
    question = models.OneToOneField(
        AIInterviewQuestion, on_delete=models.CASCADE, related_name="answer"
    )
    transcript = models.TextField(blank=True)
    audio_path = models.CharField(max_length=500, blank=True)
    duration_s = models.PositiveIntegerField(default=0)
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "ai_interview_answers"


class Recording(CompanyScopedModel):
    """Saved only after the candidate's recording consent (brief §6.3); deleted by retention."""

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="recordings")
    consent = models.ForeignKey("platform.Consent", on_delete=models.PROTECT, related_name="+")
    path = models.CharField(max_length=500)
    duration_s = models.PositiveIntegerField(default=0)
    size_bytes = models.PositiveBigIntegerField(default=0)
    delete_after = models.DateField()
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "recordings"
        indexes = [models.Index(fields=["company", "delete_after"], name="ix_recording_retention")]


class Transcript(CompanyScopedModel):
    interview = models.OneToOneField(Interview, on_delete=models.CASCADE, related_name="transcript")
    recording = models.ForeignKey(Recording, null=True, blank=True, on_delete=models.SET_NULL)
    language = models.CharField(max_length=10, default="en-IN")
    text = models.TextField()
    segments = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "transcripts"


class Scorecard(CompanyScopedModel):
    """Round 1: technical 35, problem solving 25, practical 20, communication 10, confidence 10."""

    interview = models.OneToOneField(Interview, on_delete=models.CASCADE, related_name="scorecard")
    technical = models.DecimalField(max_digits=5, decimal_places=2)
    problem_solving = models.DecimalField(max_digits=5, decimal_places=2)
    practical = models.DecimalField(max_digits=5, decimal_places=2)
    communication = models.DecimalField(max_digits=5, decimal_places=2)
    confidence = models.DecimalField(max_digits=5, decimal_places=2)
    weights = models.JSONField()
    total = models.DecimalField(max_digits=5, decimal_places=2)
    result = models.CharField(max_length=4, choices=PassFail.choices)
    summary = models.TextField()
    evidence = models.JSONField(default=list)
    ai_result = models.ForeignKey(
        "ai_engine.AIResult", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "scorecards"


class InterviewFeedback(CompanyScopedModel):
    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="feedback")
    author = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    rating = models.PositiveSmallIntegerField(help_text="1–5")
    notes = models.TextField()

    class Meta:
        db_table = "interview_feedback"


class CalendarEvent(CompanyScopedModel):
    class Provider(models.TextChoices):
        OUTLOOK = "outlook", "Outlook (Graph)"
        GOOGLE = "google", "Google Calendar"

    interview = models.ForeignKey(
        Interview, on_delete=models.CASCADE, related_name="calendar_events"
    )
    provider = models.CharField(max_length=8, choices=Provider.choices)
    external_id = models.CharField(max_length=255)
    status = models.CharField(max_length=20, default="created")
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "calendar_events"
