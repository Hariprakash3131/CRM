"""Scheduling + AI interview: acceptance 5 at API level, reschedule once, no-show rules,
scorecard maths, consent before recording, audited recording view, calendar sync, speech."""

import io
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.ai_engine.models import AIResult
from apps.interviews.models import (
    AIInterviewQuestion,
    Interview,
    InterviewerAvailability,
    InterviewSlot,
    Recording,
    Scorecard,
)
from apps.interviews.services import ai_interview, booking, calendar
from apps.platform.models import AuditLog, Integration, MessageLog
from apps.platform.services.company_settings import update_settings

from .conftest import strong_answer

pytestmark = pytest.mark.django_db
P = "/api/v1/portal"


def go_live(itv):
    """Move the booked interview to 'now' so the candidate may join."""
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now())


# ---------------------------------------------------------------- acceptance 5


def test_round1_booked_ai_interview_from_cv_recorded_scorecard_pass(
    api, staff, passed, ai_slots, django_capture_on_commit_callbacks
):
    """Acceptance 5: Round 1 booked, AI interview from the CV, consented recording,
    scorecard Pass/Fail — all over the API."""
    app, user, itv = passed
    me = api(user)
    slots = me.get(f"{P}/slots/", {"interview": itv.pk}).data
    assert len(slots) == 4
    with django_capture_on_commit_callbacks(execute=True):
        r = me.post(f"{P}/interviews/{itv.pk}/book/", {"slot": slots[0]["id"]}, format="json")
    assert r.status_code == 200 and r.data["status"] == "scheduled"
    app.refresh_from_db()
    assert app.status == "round1_scheduled"
    assert MessageLog.objects.filter(
        template__code="interview_scheduled", channel="email", related_id=itv.pk
    ).exists()

    go_live(itv)
    r = me.post(f"{P}/ai-interview/{itv.pk}/start/", {"recording_consent": True}, format="json")
    assert r.status_code == 200, r.data
    st = r.data
    assert st["status"] == "in_progress" and 8 <= st["total"] <= 12 and st["recording_allowed"]
    assert 20 <= st["duration_min"] <= 30
    assert AIResult.objects.filter(function="generate_questions").exists()
    assert AIInterviewQuestion.objects.filter(interview=itv, source="cv").exists()  # from the CV

    # consented recording
    up = me.post(
        f"{P}/ai-interview/{itv.pk}/recording-url/", {"content_type": "video/webm"}, format="json"
    ).data
    assert (
        me.generic("PUT", up["url"], b"fictional recording", content_type="video/webm").status_code
        == 201
    )

    while st["question"]:
        q = AIInterviewQuestion.objects.get(pk=st["question"]["id"])
        r = me.post(
            f"{P}/ai-interview/{itv.pk}/answer/",
            {"question": q.pk, "transcript": strong_answer(q), "duration_s": 90},
            format="json",
        )
        assert r.status_code == 200, r.data
        st = r.data
    r = me.post(
        f"{P}/ai-interview/{itv.pk}/recording/",
        {"path": up["path"], "duration_s": 1500, "size_bytes": 19},
        format="json",
    )
    assert r.status_code == 201
    r = me.post(f"{P}/ai-interview/{itv.pk}/finish/")
    assert r.status_code == 200 and r.data["status"] == "completed" and r.data["result"] == "pass"

    card = Scorecard.objects.get(interview=itv)
    assert card.total >= 60 and card.result == "pass" and card.summary and card.evidence
    assert card.weights == {
        "technical": 35,
        "problem_solving": 25,
        "practical": 20,
        "communication": 10,
        "confidence": 10,
    }
    app.refresh_from_db()
    assert app.status == "round1_passed"

    sc = api(staff["recruiter"]).get(f"/api/v1/interviews/{itv.pk}/scorecard/").data
    assert sc["scorecard"]["result"] == "pass"
    assert all(q["reason"] and q["evidence"] for q in sc["questions"])  # every score explained
    assert sc["transcript"]["recording"] == sc["recordings"][0]["id"]
    assert "Q: " in sc["transcript"]["text"]


def test_weak_answer_gets_one_follow_up_and_empty_answers_fail(api, staff, passed, ai_slots):
    app, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    go_live(itv)
    me = api(user)
    st = me.post(
        f"{P}/ai-interview/{itv.pk}/start/", {"recording_consent": False}, format="json"
    ).data
    first = st["question"]
    st = me.post(
        f"{P}/ai-interview/{itv.pk}/answer/",
        {"question": first["id"], "transcript": "Not sure."},
        format="json",
    ).data
    assert st["question"]["follow_up"] is True  # asked right after the weak answer
    follow = AIInterviewQuestion.objects.get(pk=st["question"]["id"])
    assert follow.parent_id == first["id"]
    while st["question"]:
        st = me.post(
            f"{P}/ai-interview/{itv.pk}/answer/",
            {"question": st["question"]["id"], "transcript": ""},
            format="json",
        ).data
    assert AIInterviewQuestion.objects.filter(interview=itv, source="follow_up").count() <= 3
    st = me.post(f"{P}/ai-interview/{itv.pk}/finish/").data
    assert st["result"] == "fail"
    app.refresh_from_db()
    assert app.status == "round1_scheduled"  # AI recommends; a recruiter decides the rejection
    from apps.platform.models import Notification

    assert Notification.objects.filter(user=staff["recruiter"], kind="round1_failed").exists()


# ---------------------------------------------------------------- scorecard maths


def test_scorecard_maths():
    w = {
        "technical": 35,
        "problem_solving": 25,
        "practical": 20,
        "communication": 10,
        "confidence": 10,
    }
    full = dict.fromkeys(w, 100)
    assert ai_interview.scorecard_numbers([full, full], w)["total"] == Decimal("100.00")
    q1 = {
        "technical": 80,
        "problem_solving": 60,
        "practical": 50,
        "communication": 90,
        "confidence": 70,
    }
    out = ai_interview.scorecard_numbers([q1, None], w)  # second question unanswered = 0
    assert out["dimensions"]["technical"] == Decimal("40.00")
    # 0.35*40 + 0.25*30 + 0.20*25 + 0.10*45 + 0.10*35 = 14 + 7.5 + 5 + 4.5 + 3.5
    assert out["total"] == Decimal("34.50")
    one = ai_interview.scorecard_numbers([q1], w)["total"]
    assert one == Decimal("69.00")  # 28 + 15 + 10 + 9 + 7


def test_pass_mark_and_weights_come_from_settings(company_a, staff, passed, ai_slots):
    update_settings(company_a, {"round1.pass_percent": 99}, staff["admin"])
    app, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    go_live(itv)
    itv = ai_interview.start(Interview.objects.get(pk=itv.pk), recording_consent=False, user=user)
    while (q := ai_interview.next_question(itv)) is not None:
        ai_interview.answer(itv, question_id=q.pk, transcript=strong_answer(q))
    card = ai_interview.finish(itv)
    assert card.total < 99 and card.result == "fail"


# ---------------------------------------------------------------- reschedule once


def test_candidate_can_reschedule_once(api, passed, ai_slots, django_capture_on_commit_callbacks):
    app, user, itv = passed
    me = api(user)
    me.post(f"{P}/interviews/{itv.pk}/book/", {"slot": ai_slots[0].pk}, format="json")
    r = me.post(f"{P}/interviews/{itv.pk}/reschedule/", {"slot": ai_slots[1].pk}, format="json")
    assert r.status_code == 200 and r.data["status"] == "rescheduled"
    assert r.data["reschedule_count"] == 1
    ai_slots[0].refresh_from_db()
    assert ai_slots[0].is_booked is False  # old slot released
    r = me.post(f"{P}/interviews/{itv.pk}/reschedule/", {"slot": ai_slots[2].pk}, format="json")
    assert r.status_code == 409 and r.data["code"] == "reschedule_limit"
    assert Interview.objects.get(pk=itv.pk).slot_id == ai_slots[1].pk


def test_staff_move_does_not_use_the_candidate_reschedule(api, staff, passed, ai_slots):
    _, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    url = f"/api/v1/interviews/{itv.pk}/reschedule/"
    rec = api(staff["recruiter"])
    assert rec.post(url, {"slot": ai_slots[1].pk}, format="json").status_code == 400
    r = rec.post(url, {"slot": ai_slots[1].pk, "reason": "Server maintenance"}, format="json")
    assert r.status_code == 200 and r.data["reschedule_count"] == 0
    assert AuditLog.objects.filter(action="interview.reschedule").exists()
    r = api(user).post(
        f"{P}/interviews/{itv.pk}/reschedule/", {"slot": ai_slots[2].pk}, format="json"
    )
    assert r.status_code == 200  # the candidate still has their one reschedule


def test_cannot_book_taken_slot_or_reschedule_too_late(api, company_a, passed, ai_slots, make_user):
    _, user, itv = passed
    ai_slots[0].is_booked = True
    ai_slots[0].save()
    r = api(user).post(f"{P}/interviews/{itv.pk}/book/", {"slot": ai_slots[0].pk}, format="json")
    assert r.status_code == 409 and r.data["code"] == "slot_taken"
    booking.book_slot(itv, ai_slots[1].pk)
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now() + timedelta(minutes=30))
    r = api(user).post(
        f"{P}/interviews/{itv.pk}/reschedule/", {"slot": ai_slots[2].pk}, format="json"
    )
    assert r.data["code"] == "too_late"


# ---------------------------------------------------------------- no-show rules


def test_no_show_once_gives_one_more_slot_then_no_show(
    passed, ai_slots, django_capture_on_commit_callbacks
):
    app, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now() - timedelta(hours=1))
    with django_capture_on_commit_callbacks(execute=True):
        assert booking.detect_no_shows() == 1
    itv.refresh_from_db()
    assert itv.status == "pending_slot" and itv.no_show_count == 1 and itv.scheduled_at is None
    assert MessageLog.objects.filter(template__code="interview_missed", related_id=itv.pk).exists()
    app.refresh_from_db()
    assert app.status != "no_show"

    booking.book_slot(itv, ai_slots[1].pk)  # the one more slot
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now() - timedelta(hours=1))
    assert booking.detect_no_shows() == 1
    itv.refresh_from_db()
    app.refresh_from_db()
    assert itv.status == "no_show" and itv.no_show_count == 2 and app.status == "no_show"


def test_staff_no_show_rules(api, staff, passed, ai_slots):
    _, _, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    url = f"/api/v1/interviews/{itv.pk}/no-show/"
    r = api(staff["recruiter"]).post(url)
    assert r.status_code == 409 and r.data["code"] == "not_yet"  # time has not passed
    Interview.objects.filter(pk=itv.pk).update(
        scheduled_at=timezone.now() - timedelta(hours=1),
        started_at=timezone.now() - timedelta(hours=1),
    )
    assert api(staff["recruiter"]).post(url).data["code"] == "already_started"


def test_joining_window(api, passed, ai_slots):
    _, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    r = api(user).post(
        f"{P}/ai-interview/{itv.pk}/start/", {"recording_consent": True}, format="json"
    )
    assert r.status_code == 409 and r.data["code"] == "too_early"


# ---------------------------------------------------------------- reminders


def test_reminders_24h_and_1h(passed, ai_slots):
    _, _, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now() + timedelta(hours=5))
    assert booking.send_reminders() == {"24h": 1, "1h": 0}
    assert booking.send_reminders() == {"24h": 0, "1h": 0}  # once
    Interview.objects.filter(pk=itv.pk).update(scheduled_at=timezone.now() + timedelta(minutes=40))
    assert booking.send_reminders() == {"24h": 0, "1h": 1}
    assert MessageLog.objects.filter(template__code="interview_reminder").count() == 4  # +WA


# ---------------------------------------------------------------- recording: consent + audit


def test_recording_needs_consent(api, passed, ai_slots):
    _, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    go_live(itv)
    me = api(user)
    me.post(f"{P}/ai-interview/{itv.pk}/start/", {"recording_consent": False}, format="json")
    r = me.post(
        f"{P}/ai-interview/{itv.pk}/recording-url/", {"content_type": "video/webm"}, format="json"
    )
    assert r.status_code == 403 and r.data["code"] == "consent_required"
    r = me.post(
        f"{P}/ai-interview/{itv.pk}/recording/",
        {
            "path": f"companies/{itv.company_id}/interviews/{itv.pk}/recording-1.webm",
            "duration_s": 5,
            "size_bytes": 5,
        },
        format="json",
    )
    assert r.status_code == 403 and not Recording.objects.exists()


def test_recording_view_is_audited_and_scoped(api, staff, company_b, make_user, passed, ai_slots):
    _, user, itv = passed
    booking.book_slot(itv, ai_slots[0].pk)
    go_live(itv)
    me = api(user)
    me.post(f"{P}/ai-interview/{itv.pk}/start/", {"recording_consent": True}, format="json")
    up = me.post(
        f"{P}/ai-interview/{itv.pk}/recording-url/", {"content_type": "video/webm"}, format="json"
    ).data
    me.generic("PUT", up["url"], b"fictional", content_type="video/webm")
    rec_id = me.post(
        f"{P}/ai-interview/{itv.pk}/recording/",
        {"path": up["path"], "duration_s": 60, "size_bytes": 9},
        format="json",
    ).data["id"]
    rec = Recording.objects.get(pk=rec_id)
    assert rec.delete_after == timezone.localdate() + timedelta(days=90)  # retention setting

    r = api(staff["hr"]).get(f"/api/v1/recordings/{rec_id}/")
    assert r.status_code == 200 and api().get(r.data["url"]).status_code == 200
    log = AuditLog.objects.get(action="recording.view")
    assert log.actor == staff["hr"] and log.object_id == str(rec_id)
    assert (
        api(make_user(company_b, "HR Manager")).get(f"/api/v1/recordings/{rec_id}/").status_code
        == 404
    )
    assert api(staff["recruiter2"]).get(f"/api/v1/recordings/{rec_id}/").status_code == 404
    assert api(user).get(f"/api/v1/recordings/{rec_id}/").status_code == 403  # candidate


# ---------------------------------------------------------------- availability + slots


def test_slots_generated_inside_availability(api, company_a, staff):
    interviewer = staff["interviewer"]
    day = timezone.localdate() + timedelta(days=7)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    tz = timezone.get_current_timezone()
    from datetime import datetime, time

    InterviewerAvailability.objects.create(
        company=company_a,
        interviewer=interviewer,
        start_at=datetime.combine(day, time(10, 0), tz),
        end_at=datetime.combine(day, time(12, 0), tz),
    )
    r = api(staff["hr"]).post(
        "/api/v1/slots/generate/",
        {
            "round": "hr",
            "interviewer": interviewer.pk,
            "date_from": str(day),
            "date_to": str(day),
            "day_start": "09:00",
            "day_end": "17:00",
            "duration_min": 30,
        },
        format="json",
    )
    assert r.status_code == 201 and len(r.data) == 4  # 10:00–12:00 only
    again = api(staff["hr"]).post(
        "/api/v1/slots/generate/",
        {"round": "hr", "interviewer": interviewer.pk, "date_from": str(day), "date_to": str(day)},
        format="json",
    )
    assert again.status_code == 201 and again.data == []  # no overlaps
    ai = api(staff["hr"]).post(
        "/api/v1/slots/generate/",
        {
            "round": "round1",
            "date_from": str(day),
            "date_to": str(day),
            "day_start": "10:00",
            "day_end": "11:00",
            "parallel": 3,
        },
        format="json",
    )
    assert len(ai.data) == 6  # 2 times x 3 candidates in parallel
    assert InterviewSlot.objects.filter(round="round1").count() == 6


def test_interviewer_manages_own_availability(api, staff):
    me = api(staff["interviewer"])
    body = {"start_at": "2026-12-10T10:00:00+05:30", "end_at": "2026-12-10T13:00:00+05:30"}
    r = me.post("/api/v1/availability/", body, format="json")
    assert r.status_code == 201 and r.data["interviewer"] == staff["interviewer"].pk
    other = me.post("/api/v1/availability/", {**body, "interviewer": staff["hr"].pk}, format="json")
    assert other.status_code == 403
    bad = me.post(
        "/api/v1/availability/", {**body, "end_at": "2026-12-10T09:00:00+05:30"}, format="json"
    )
    assert bad.status_code == 400


# ---------------------------------------------------------------- calendar sync + speech


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_outlook_event_created_and_moved(
    company_a, passed, ai_slots, monkeypatch, django_capture_on_commit_callbacks
):
    Integration.objects.create(
        company=company_a,
        kind="outlook",
        is_enabled=True,
        config={
            "tenant_id": "t-1",
            "client_id": "c-1",
            "client_secret": "s",
            "organizer": "hiring@acme.example.test",
        },
    )
    calls = []

    def urlopen(req, timeout):
        calls.append(
            (
                req.get_method(),
                req.full_url,
                json.loads(req.data or b"{}") if b"{" in (req.data or b"") else req.data,
            )
        )
        if "oauth2" in req.full_url:
            return FakeResp(json.dumps({"access_token": "tok", "expires_in": 3600}).encode())
        return FakeResp(json.dumps({"id": "evt-1"}).encode())

    monkeypatch.setattr(calendar.urllib.request, "urlopen", urlopen)
    _, user, itv = passed
    with django_capture_on_commit_callbacks(execute=True):
        booking.book_slot(itv, ai_slots[0].pk)
    itv.refresh_from_db()
    assert itv.calendar_provider == "outlook" and itv.calendar_event_id == "evt-1"
    post = next(c for c in calls if c[0] == "POST" and "/events" in c[1])
    assert "users/hiring%40acme.example.test/events" in post[1]
    assert post[2]["attendees"][0]["emailAddress"]["address"] == "nila.k@example.test"
    with django_capture_on_commit_callbacks(execute=True):
        booking.reschedule_by_candidate(itv, ai_slots[1].pk)
    assert any(c[0] == "PATCH" and c[1].endswith("/events/evt-1") for c in calls)


def test_no_calendar_configured_is_a_no_op(passed, ai_slots, django_capture_on_commit_callbacks):
    _, _, itv = passed
    with django_capture_on_commit_callbacks(execute=True):
        booking.book_slot(itv, ai_slots[0].pk)
    itv.refresh_from_db()
    assert itv.calendar_event_id == ""


def test_speech_token(api, staff, settings, monkeypatch):
    settings.AZURE_SPEECH_KEY, settings.AZURE_SPEECH_REGION = "", ""
    r = api(staff["recruiter"]).get("/api/v1/speech/token/")
    assert r.status_code == 503 and r.data["code"] == "speech_unavailable"
    settings.AZURE_SPEECH_KEY, settings.AZURE_SPEECH_REGION = "k", "centralindia"
    from apps.interviews.services import speech

    seen = {}

    def urlopen(req, timeout):
        seen.update(url=req.full_url, key=req.get_header("Ocp-apim-subscription-key"))
        return FakeResp(b"speech-token-value")

    monkeypatch.setattr(speech.urllib.request, "urlopen", urlopen)
    from django.core.cache import cache

    cache.delete("speech-token:centralindia")
    r = api(staff["recruiter"]).get("/api/v1/speech/token/")
    assert r.data == {"token": "speech-token-value", "region": "centralindia", "expires_in": 540}
    assert seen["url"].startswith("https://centralindia.api.cognitive.microsoft.com/sts/")
    assert seen["key"] == "k"
    assert api().get("/api/v1/speech/token/").status_code == 401


# ---------------------------------------------------------------- isolation + portal scope


def test_other_candidate_and_company_cannot_touch_interview(
    api, company_a, company_b, make_user, passed, ai_slots
):
    _, _, itv = passed
    stranger = make_user(company_a, None, user_type="candidate", email="other@example.test")
    r = api(stranger).post(
        f"{P}/interviews/{itv.pk}/book/", {"slot": ai_slots[0].pk}, format="json"
    )
    assert r.status_code == 404
    b = api(make_user(company_b, "HR Manager"))
    assert b.get("/api/v1/interviews/").data["results"] == []
    assert b.get(f"/api/v1/interviews/{itv.pk}/scorecard/").status_code == 404


def test_calendar_date_filter_uses_ist_days(api, staff, passed):
    """date_from / date_to select whole days in IST (the calendar asks for one week)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    _, _, itv = passed
    ist = ZoneInfo("Asia/Kolkata")
    # 00:30 IST on 10 Dec is still 9 Dec in UTC: it must count as 10 Dec
    Interview.objects.filter(pk=itv.pk).update(
        scheduled_at=datetime(2026, 12, 10, 0, 30, tzinfo=ist)
    )
    url = "/api/v1/interviews/"

    def ids(**q):
        return [r["id"] for r in api(staff["recruiter"]).get(url, q).data["results"]]

    assert itv.pk in ids(date_from="2026-12-10", date_to="2026-12-10")
    assert itv.pk not in ids(date_to="2026-12-09")
    assert itv.pk not in ids(date_from="2026-12-11")
    r = api(staff["recruiter"]).get(url, {"date_from": "10-12-2026"})
    assert r.status_code == 400 and r.data["code"] == "invalid_date"
