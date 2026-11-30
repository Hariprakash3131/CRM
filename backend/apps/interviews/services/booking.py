"""Interview scheduling (brief §5 steps 9–10, build guide Step 8). Shared by the candidate portal,
the chatbot (P6) and staff screens.

Rules on the server (rule 6):
- a slot is booked once (row lock); lead time 1 hour;
- the candidate may reschedule `interviews.reschedule_limit` times (brief: once);
- a missed interview → reminder + one more slot (back to "waiting for slot"); a second miss →
  interview No-show and the application status No-show;
- reminders 24 hours and 1 hour before (Celery beat).
Calendar events (Outlook / Google) and messages are sent after the transaction commits.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.candidates.models import TimelineEvent
from apps.candidates.services.status import change_status
from apps.interviews.models import (
    Interview,
    InterviewerAvailability,
    InterviewKind,
    InterviewRound,
    InterviewSlot,
    InterviewStatus,
)
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.services.audit import log_event
from apps.platform.services.company_settings import get_setting
from common.statuses import CandidateStatus

log = logging.getLogger(__name__)
MIN_LEAD = timedelta(hours=1)
NO_SHOW_GRACE = timedelta(minutes=15)
ST = InterviewStatus
BOOKED = {ST.SCHEDULED, ST.RESCHEDULED}
MAX_GENERATED = 500


class SlotTaken(Exception):
    pass


class ScheduleError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


# ------------------------------------------------------------------ helpers


def _event(interview, kind, title, payload=None, actor=None):
    TimelineEvent.objects.create(
        company_id=interview.company_id,
        candidate_id=interview.application.candidate_id,
        application_id=interview.application_id,
        kind=kind,
        title=title,
        payload={"interview_id": interview.pk, **(payload or {})},
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )


def when_text(interview) -> str:
    tz = ZoneInfo(interview.application.job.company.timezone or settings.TIME_ZONE)
    return interview.scheduled_at.astimezone(tz).strftime("%a %d %b %Y, %I:%M %p")


def notify_candidate(interview, template_code: str, channels=("email", "whatsapp"), **extra):
    app = interview.application
    cand = app.candidate
    context = {
        "name": cand.full_name,
        "job_title": app.job.title,
        "round": interview.get_round_display(),
        "when": when_text(interview) if interview.scheduled_at else "",
        "portal_url": f"{settings.CAREER_SITE_URL}/portal/interviews/{interview.pk}",
        "meeting_link": interview.meeting_link or "",
        **extra,
    }
    for channel in channels:
        to = cand.email if channel == "email" else cand.phone
        if not to:
            continue
        try:
            send_message(
                app.job.company,
                channel=channel,
                to=to,
                template_code=template_code,
                context=context,
                related=interview,
            )
        except TemplateNotFound:
            log.warning("template %s/%s missing", template_code, channel)


def _after_commit_sync(interview_id: int) -> None:
    from apps.interviews.tasks import sync_calendar

    transaction.on_commit(lambda: sync_calendar.delay(interview_id))


def waiting_interviews(candidate):
    return Interview.objects.filter(
        company_id=candidate.company_id,
        application__candidate=candidate,
        status=ST.PENDING_SLOT,
    ).select_related("application__job")


def free_slots(interview: Interview, limit: int = 3):
    job_id = interview.application.job_id
    qs = (
        InterviewSlot.objects.filter(
            company_id=interview.company_id,
            round=interview.round,
            is_booked=False,
            start_at__gte=timezone.now() + MIN_LEAD,
        )
        .filter(Q(job_id=job_id) | Q(job__isnull=True))
        .order_by("start_at")
    )
    if interview.interviewer_id and interview.kind == InterviewKind.HUMAN:
        qs = qs.filter(Q(interviewer_id=interview.interviewer_id) | Q(interviewer__isnull=True))
    return list(qs[:limit])


def _take_slot(interview: Interview, slot_id: int) -> InterviewSlot:
    slot = (
        InterviewSlot.objects.select_for_update()
        .filter(pk=slot_id, company_id=interview.company_id)
        .first()
    )
    job_ok = slot is not None and slot.job_id in (None, interview.application.job_id)
    if (
        slot is None
        or not job_ok
        or slot.is_booked
        or slot.round != interview.round
        or slot.start_at < timezone.now() + MIN_LEAD
    ):
        raise SlotTaken
    slot.is_booked = True
    slot.save(update_fields=["is_booked", "updated_at"])
    return slot


def _place(interview: Interview, slot: InterviewSlot) -> None:
    interview.slot = slot
    interview.scheduled_at = slot.start_at
    minutes = int((slot.end_at - slot.start_at).total_seconds() // 60) or 30
    if interview.round == InterviewRound.ROUND1 and interview.kind == InterviewKind.AI:
        minutes = max(20, min(30, minutes))  # brief §6.3: 20–30 minutes
    interview.duration_min = minutes
    if slot.interviewer_id:
        interview.interviewer_id = slot.interviewer_id
    interview.reminder_sent_at = interview.reminder_1h_sent_at = None


def _release(interview: Interview) -> None:
    if interview.slot_id:
        InterviewSlot.objects.filter(pk=interview.slot_id).update(is_booked=False)


# ------------------------------------------------------------------ booking


@transaction.atomic
def book_slot(interview: Interview, slot_id: int, *, actor=None, via: str = "") -> Interview:
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate")
        .get(pk=interview.pk)
    )
    if interview.status != ST.PENDING_SLOT:
        raise SlotTaken
    slot = _take_slot(interview, slot_id)
    _place(interview, slot)
    interview.status = ST.SCHEDULED
    interview.save()
    app = interview.application
    if interview.round == InterviewRound.ROUND1 and app.status == CandidateStatus.APTITUDE_PASSED:
        change_status(app, CandidateStatus.ROUND1_SCHEDULED, actor=actor)
    if interview.round == InterviewRound.HR and app.status in (
        CandidateStatus.ROUND2_PASSED,
        CandidateStatus.CLIENT_APPROVED,
    ):
        change_status(app, CandidateStatus.HR_INTERVIEW, actor=actor)
    _event(
        interview,
        "interview_booked",
        f"Interview slot booked ({interview.get_round_display()})",
        {"slot_id": slot.pk, "via": via, "at": slot.start_at.isoformat()},
        actor,
    )
    pk = interview.pk
    transaction.on_commit(
        lambda: notify_candidate(Interview.objects.get(pk=pk), "interview_scheduled")
    )
    _after_commit_sync(pk)
    return interview


@transaction.atomic
def reschedule_by_candidate(interview: Interview, slot_id: int, *, actor=None) -> Interview:
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate")
        .get(pk=interview.pk)
    )
    limit = int(get_setting(interview.application.job.company, "interviews.reschedule_limit"))
    if interview.status not in BOOKED:
        raise ScheduleError("not_scheduled", "Only a scheduled interview can be moved.", 409)
    if interview.reschedule_count >= limit:
        raise ScheduleError(
            "reschedule_limit",
            f"An interview can be rescheduled {limit} time(s) only. Contact the recruiter.",
            409,
        )
    if interview.scheduled_at <= timezone.now() + MIN_LEAD:
        raise ScheduleError("too_late", "It is too close to the interview to reschedule.", 409)
    old = interview.scheduled_at
    try:
        slot = _take_slot(interview, slot_id)
    except SlotTaken as exc:
        raise ScheduleError("slot_taken", "That slot is no longer free.", 409) from exc
    _release(interview)
    _place(interview, slot)
    interview.status = ST.RESCHEDULED
    interview.reschedule_count += 1
    interview.save()
    _event(
        interview,
        "interview_rescheduled",
        "Candidate rescheduled the interview",
        {"from": old.isoformat(), "to": slot.start_at.isoformat(), "by": "candidate"},
        actor,
    )
    pk = interview.pk
    transaction.on_commit(
        lambda: notify_candidate(Interview.objects.get(pk=pk), "interview_scheduled")
    )
    _after_commit_sync(pk)
    return interview


@transaction.atomic
def reschedule_by_staff(
    interview: Interview, *, slot_id: int, reason: str, actor, request=None
) -> Interview:
    """Recruiter moves the interview (does not use the candidate's one reschedule)."""
    if not (reason or "").strip():
        raise ScheduleError("reason_required", "Write why the interview is moved.")
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate")
        .get(pk=interview.pk)
    )
    if interview.status not in BOOKED | {ST.PENDING_SLOT}:
        raise ScheduleError("not_movable", "This interview can no longer be moved.", 409)
    old = interview.scheduled_at
    try:
        slot = _take_slot(interview, slot_id)
    except SlotTaken as exc:
        raise ScheduleError("slot_taken", "That slot is no longer free.", 409) from exc
    _release(interview)
    _place(interview, slot)
    interview.status = ST.RESCHEDULED if old else ST.SCHEDULED
    interview.save()
    log_event(
        company=interview.company_id,
        actor=actor,
        action="interview.reschedule",
        obj=interview,
        reason=reason,
        changes={"from": old.isoformat() if old else None, "to": slot.start_at.isoformat()},
        request=request,
    )
    _event(
        interview,
        "interview_rescheduled",
        "Recruiter moved the interview",
        {"to": slot.start_at.isoformat(), "by": "staff", "reason": reason},
        actor,
    )
    pk = interview.pk
    transaction.on_commit(
        lambda: notify_candidate(Interview.objects.get(pk=pk), "interview_scheduled")
    )
    _after_commit_sync(pk)
    return interview


# ------------------------------------------------------------------ no-show


@transaction.atomic
def mark_no_show(interview: Interview, *, actor=None, request=None) -> Interview:
    """First miss: reminder + one more slot. Second miss: No-show (interview + application)."""
    interview = (
        Interview.objects.select_for_update()
        .select_related("application__job__company", "application__candidate")
        .get(pk=interview.pk)
    )
    if interview.status not in BOOKED:
        raise ScheduleError("not_scheduled", "Only a scheduled interview can be a no-show.", 409)
    if interview.scheduled_at > timezone.now():
        raise ScheduleError("not_yet", "The interview time has not passed yet.", 409)
    if interview.started_at:
        raise ScheduleError("already_started", "The candidate joined this interview.", 409)
    interview.no_show_count += 1
    missed_at = interview.scheduled_at
    if actor is not None:
        log_event(
            company=interview.company_id,
            actor=actor,
            action="interview.no_show",
            obj=interview,
            changes={"no_show_count": interview.no_show_count},
            request=request,
        )
    pk = interview.pk
    transaction.on_commit(lambda: _delete_calendar(pk))
    if interview.no_show_count == 1:
        interview.status = ST.PENDING_SLOT
        interview.slot = None
        interview.scheduled_at = None
        interview.save()
        _event(
            interview,
            "interview_missed",
            "Missed the interview: reminder sent, one more slot offered",
            {"missed_at": missed_at.isoformat()},
            actor,
        )
        transaction.on_commit(
            lambda: notify_candidate(Interview.objects.get(pk=pk), "interview_missed")
        )
        return interview
    interview.status = ST.NO_SHOW
    interview.save()
    change_status(
        interview.application,
        CandidateStatus.NO_SHOW,
        actor=actor,
        reason="Missed the interview twice",
    )
    _event(
        interview,
        "interview_no_show",
        "No-show: missed the interview twice",
        {"missed_at": missed_at.isoformat()},
        actor,
    )
    return interview


def _delete_calendar(pk: int) -> None:
    from apps.interviews.tasks import delete_calendar_event

    delete_calendar_event.delay(pk)


def detect_no_shows() -> int:
    """Beat: AI interviews whose time passed without the candidate joining."""
    now = timezone.now()
    count = 0
    for itv in Interview.objects.filter(
        kind=InterviewKind.AI,
        status__in=BOOKED,
        started_at__isnull=True,
        scheduled_at__isnull=False,
    ).only("id", "scheduled_at", "duration_min"):
        if itv.scheduled_at + timedelta(minutes=itv.duration_min) + NO_SHOW_GRACE < now:
            try:
                mark_no_show(itv)
                count += 1
            except ScheduleError:
                pass
    return count


# ------------------------------------------------------------------ reminders


def send_reminders() -> dict:
    now = timezone.now()
    sent = {"24h": 0, "1h": 0}
    base = Interview.objects.filter(status__in=BOOKED, scheduled_at__gt=now)
    for itv in base.filter(
        reminder_sent_at__isnull=True,
        scheduled_at__lte=now + timedelta(hours=24),
        scheduled_at__gt=now + timedelta(hours=1),
    ):
        notify_candidate(itv, "interview_reminder", hours="24")
        Interview.objects.filter(pk=itv.pk).update(reminder_sent_at=now)
        sent["24h"] += 1
    for itv in base.filter(
        reminder_1h_sent_at__isnull=True, scheduled_at__lte=now + timedelta(hours=1)
    ):
        notify_candidate(itv, "interview_reminder", hours="1")
        Interview.objects.filter(pk=itv.pk).update(reminder_1h_sent_at=now, reminder_sent_at=now)
        sent["1h"] += 1
    return sent


# ------------------------------------------------------------------ slot generation


def generate_slots(
    company,
    *,
    round: str,
    date_from: date,
    date_to: date,
    day_start: time,
    day_end: time,
    duration_min: int = 30,
    gap_min: int = 0,
    job=None,
    interviewer=None,
    parallel: int = 1,
    weekdays_only: bool = True,
) -> list:
    """Cut working hours into slots (company time zone). With an interviewer, only inside their
    availability and not overlapping their other slots. AI rounds may run `parallel` slots."""
    if date_to < date_from or (date_to - date_from).days > 60:
        raise ScheduleError("bad_range", "Choose a date range of at most 60 days.")
    if interviewer is None and round != InterviewRound.ROUND1:
        raise ScheduleError("interviewer_required", "Human rounds need an interviewer.")
    tz = ZoneInfo(company.timezone or settings.TIME_ZONE)
    step = timedelta(minutes=duration_min + gap_min)
    length = timedelta(minutes=duration_min)
    windows = []
    if interviewer is not None:
        windows = list(
            InterviewerAvailability.objects.filter(
                company=company,
                interviewer=interviewer,
                end_at__gt=datetime.combine(date_from, time.min, tz),
                start_at__lt=datetime.combine(date_to + timedelta(days=1), time.min, tz),
            ).values_list("start_at", "end_at")
        )
        taken = list(
            InterviewSlot.objects.filter(company=company, interviewer=interviewer).values_list(
                "start_at", "end_at"
            )
        )
    created, day = [], date_from
    now = timezone.now()
    while day <= date_to:
        if not (weekdays_only and day.weekday() >= 5):
            start = datetime.combine(day, day_start, tz)
            end_of_day = datetime.combine(day, day_end, tz)
            while start + length <= end_of_day:
                s, e = start, start + length
                ok = s > now + MIN_LEAD
                if interviewer is not None:
                    ok = (
                        ok
                        and any(a <= s and e <= b for a, b in windows)
                        and not any(a < e and s < b for a, b in taken)
                    )
                if ok:
                    for _ in range(1 if interviewer is not None else max(1, parallel)):
                        created.append(
                            InterviewSlot(
                                company=company,
                                round=round,
                                job=job,
                                interviewer=interviewer,
                                start_at=s,
                                end_at=e,
                            )
                        )
                        if len(created) > MAX_GENERATED:
                            raise ScheduleError(
                                "too_many", f"At most {MAX_GENERATED} slots per request."
                            )
                start += step
        day += timedelta(days=1)
    return InterviewSlot.objects.bulk_create(created)
