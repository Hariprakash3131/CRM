"""Aptitude + proctoring: acceptance 3 and 4 at API level, strike machine, integrity maths,
frozen attempts, review before rejection, token expiry, marking, CSV import, isolation."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.aptitude.models import Question, TestAttempt, TestInvite
from apps.aptitude.services import engine
from apps.candidates.models import StatusHistory
from apps.interviews.models import Interview
from apps.platform.models import AuditLog, Consent, MessageLog
from apps.platform.services.company_settings import update_settings

from .conftest import Taker, token_from_email

pytestmark = pytest.mark.django_db


@pytest.fixture
def invited(api, staff, apt_test, shortlisted, django_capture_on_commit_callbacks):
    def _invite(n=1):
        apps = shortlisted(n)
        with django_capture_on_commit_callbacks(execute=True):
            r = api(staff["recruiter"]).post(
                f"/api/v1/tests/{apt_test.pk}/invite/",
                {"applications": [a.pk for a in apps]},
                format="json",
            )
        assert r.status_code == 200 and all(x["error"] is None for x in r.data), r.data
        return [(a, Taker(api, token_from_email(a))) for a in apps]

    return _invite


def answer_all(taker, paper, right: int):
    for i, q in enumerate(paper["questions"]):
        r = taker.answer_right(q) if i < right else taker.answer_wrong(q)
        assert r.status_code == 200, r.data


# ---------------------------------------------------------------- invite


def test_invite_emails_a_link_and_moves_status(invited):
    ((app, taker),) = invited()
    app.refresh_from_db()
    assert app.status == "aptitude_invited"
    assert MessageLog.objects.filter(template__code="aptitude_invite", channel="whatsapp").exists()
    r = taker.get()
    assert r.status_code == 200 and r.data["status"] == "not_started"
    assert r.data["question_count"] == 6 and r.data["questions"] == []


def test_only_shortlisted_can_be_invited(api, staff, apt_test, shortlisted):
    (app,) = shortlisted()
    app.status = "applied"
    app.save()
    r = api(staff["recruiter"]).post(
        f"/api/v1/tests/{apt_test.pk}/invite/", {"applications": [app.pk]}, format="json"
    )
    assert r.data[0]["error"] and not TestInvite.objects.exists()


# ---------------------------------------------------------------- acceptance 3: precheck


@pytest.mark.parametrize("off", ["camera", "microphone", "screen_share", "fullscreen"])
def test_test_will_not_start_without_camera_mic_or_screen_share(invited, off):
    ((_, taker),) = invited()
    taker.get()
    taker.precheck(**{off: False})
    taker.consent()
    r = taker.start()
    assert r.status_code == 409 and r.data["code"] == "precheck_failed"
    assert TestAttempt.objects.get().status == "precheck"


def test_start_needs_id_match_and_consent(invited):
    ((_, taker),) = invited()
    taker.get()
    taker.precheck()
    assert taker.consent(recording=False).status_code == 400
    assert not Consent.objects.exists()
    r = taker.start()
    assert r.status_code == 409 and r.data["code"] == "consent_required"
    taker.consent()
    taker.precheck(id_match_score=0.3)  # face does not match the ID photo
    r = taker.start()
    assert r.status_code == 409 and r.data["code"] == "precheck_failed"
    assert "ID photo" in r.data["message"]


def test_start_creates_random_paper_and_hides_answers(invited):
    (_, a), (_, b) = invited(2)
    pa, pb = a.ready(), b.ready()
    assert len(pa["questions"]) == 6 and pa["seconds_left"] > 29 * 60
    assert {q["kind"] for q in pa["questions"]} == {"mcq_single"}
    assert all("answer" not in q for q in pa["questions"])
    attempt = TestAttempt.objects.get(pk=a.attempt_id)
    picked = [aq.question.difficulty for aq in attempt.questions.select_related("question")]
    assert sorted(picked) == sorted(["easy"] * 3 + ["medium"] * 2 + ["hard"])
    # different order (questions or options) for different candidates, almost surely
    sig = lambda p: [(q["id"], tuple(q["options"])) for q in p["questions"]]  # noqa: E731
    assert sig(pa) != sig(pb)
    kinds = set(Consent.objects.filter(context_id=attempt.pk).values_list("kind", flat=True))
    assert kinds == {"proctoring", "recording"}
    assert a.start().data["questions"] == pa["questions"]  # reload: same paper


# ---------------------------------------------------------------- acceptance 3: strikes


def test_three_strike_machine_logs_clips_and_freezes(api, staff, invited):
    ((app, taker),) = invited()
    paper = taker.ready()
    taker.answer_right(paper["questions"][0])

    expected = [
        ("tab_switch", "warning", 10),
        ("multiple_faces", "final_warning", 35),
        ("no_face", "frozen", 50),
    ]
    for kind, action, _ in expected:
        r = taker.violate(kind)
        assert r.status_code == 201 and r.data["action"] == action, r.data
        clip = taker.post_a(
            "clip-url",
            {"kind": "clip", "violation": r.data["violation"], "content_type": "video/webm"},
        )
        put = taker.c.generic(
            "PUT", clip.data["url"], b"fictional webm bytes", content_type="video/webm"
        )
        assert put.status_code == 201
    attempt = TestAttempt.objects.get()
    assert attempt.status == "frozen" and attempt.strikes == 3
    assert attempt.integrity_score == 100 - 10 - 25 - 15  # points from brief / settings
    assert attempt.review_status == "pending" and attempt.passed is None
    assert [v.strike_no for v in attempt.violations.all()] == [1, 2, 3]
    assert all(v.clip_path for v in attempt.violations.all())
    app.refresh_from_db()
    assert app.status == "under_integrity_review"

    # frozen attempts cannot answer, report more violations or submit
    assert taker.answer_right(paper["questions"][1]).data["code"] == "test_frozen"
    assert taker.violate("tab_switch").data["code"] == "test_frozen"
    assert TestAttempt.objects.get().strikes == 3

    # recruiter watches a clip: short-lived link, audit row (rule 7)
    v = attempt.violations.first()
    r = api(staff["recruiter"]).get(
        f"/api/v1/attempts/{attempt.pk}/evidence/", {"violation": v.pk, "kind": "clip"}
    )
    assert r.status_code == 200
    assert api().get(r.data["url"]).status_code == 200
    assert AuditLog.objects.filter(action="recording.view", object_id=str(v.pk)).exists()


def test_third_strike_can_terminate(company_a, staff, invited):
    update_settings(company_a, {"proctoring.third_strike_action": "terminate"}, staff["admin"])
    ((_, taker),) = invited()
    taker.ready()
    for kind in ("tab_switch", "copy_paste", "fullscreen_exit"):
        r = taker.violate(kind)
    assert r.data["action"] == "terminated" and TestAttempt.objects.get().status == "terminated"


@pytest.mark.parametrize(
    "kinds,score",
    [
        ([], 100),
        (["tab_switch"], 90),
        (["multiple_faces", "phone_detected"], 50),
        (["looking_away", "voice_detected"], 85),
    ],
)
def test_integrity_maths(invited, kinds, score):
    ((_, taker),) = invited()
    taker.ready()
    for k in kinds:
        taker.violate(k)
    assert TestAttempt.objects.get().integrity_score == score


def test_integrity_uses_company_points_and_never_below_zero(company_a, staff, invited):
    points = {k: 60 for k in ("tab_switch", "no_face")}
    update_settings(company_a, {"proctoring.violation_points": points}, staff["admin"])
    ((_, taker),) = invited()
    taker.ready()
    taker.violate("tab_switch")
    assert TestAttempt.objects.get().integrity_score == 40
    taker.violate("no_face")
    assert TestAttempt.objects.get().integrity_score == 0


# ---------------------------------------------------------------- acceptance 4: review


def test_flagged_test_is_reviewed_before_rejection(
    api, staff, invited, django_capture_on_commit_callbacks
):
    ((app, taker),) = invited()
    paper = taker.ready()
    answer_all(taker, paper, right=1)  # 1/6 = 16.67%: would fail
    taker.violate("tab_switch")
    taker.submit()
    attempt = TestAttempt.objects.get()
    app.refresh_from_db()
    assert attempt.status == "submitted" and attempt.review_status == "pending"
    assert app.status == "under_integrity_review"  # NOT rejected yet
    assert not StatusHistory.objects.filter(application=app, to_status="rejected").exists()

    queue = api(staff["recruiter"]).get("/api/v1/proctoring/review-queue/").data["results"]
    assert [q["id"] for q in queue] == [attempt.pk]
    url = f"/api/v1/attempts/{attempt.pk}/review/"
    assert (
        api(staff["recruiter"]).post(url, {"decision": "malpractice"}, format="json").status_code
        == 400
    )  # reason required
    assert (
        api(staff["interviewer"])
        .post(url, {"decision": "valid", "reason": "x"}, format="json")
        .status_code
        == 403
    )
    r = api(staff["recruiter"]).post(
        url, {"decision": "malpractice", "reason": "Second screen visible in clip"}, format="json"
    )
    assert r.status_code == 200 and r.data["review_status"] == "malpractice"
    app.refresh_from_db()
    assert app.status == "rejected" and "malpractice" in app.status_reason
    assert AuditLog.objects.filter(action="proctoring.review", reason__contains="Second").exists()
    assert not api(staff["recruiter"]).get("/api/v1/proctoring/review-queue/").data["results"]


def test_valid_review_and_above_50_goes_to_round1(
    api, staff, invited, django_capture_on_commit_callbacks
):
    """Acceptance 4: flagged test reviewed; > 50% -> Round 1."""
    ((app, taker),) = invited()
    paper = taker.ready()
    answer_all(taker, paper, right=4)  # 4/6 = 66.67%
    taker.violate("looking_away")
    taker.submit()
    attempt = TestAttempt.objects.get()
    assert attempt.percent == Decimal("66.67") and attempt.passed is None
    with django_capture_on_commit_callbacks(execute=True):
        r = api(staff["recruiter"]).post(
            f"/api/v1/attempts/{attempt.pk}/review/",
            {"decision": "valid", "reason": "Looked at notes paper for a second; fine"},
            format="json",
        )
    assert r.status_code == 200 and r.data["passed"] is True
    app.refresh_from_db()
    assert app.status == "aptitude_passed"
    interview = Interview.objects.get(application=app)
    assert interview.round == "round1" and interview.status == "pending_slot"
    assert MessageLog.objects.filter(related_id=app.pk, template__code="round1_pick_slot").exists()


def test_no_rejection_for_eye_movement_only(api, staff, invited):
    ((_, taker),) = invited()
    taker.ready()
    for _ in range(3):
        taker.violate("looking_away")
    attempt = TestAttempt.objects.get()
    assert attempt.status == "frozen"
    r = api(staff["hr"]).post(
        f"/api/v1/attempts/{attempt.pk}/review/",
        {"decision": "malpractice", "reason": "Kept looking away"},
        format="json",
    )
    assert r.status_code == 400 and r.data["code"] == "eye_movement_only"


def test_valid_frozen_test_can_resume(api, staff, invited):
    ((_, taker),) = invited()
    paper = taker.ready()
    for kind in ("tab_switch", "tab_switch", "fullscreen_exit"):
        taker.violate(kind)
    attempt = TestAttempt.objects.get()
    r = api(staff["hr"]).post(
        f"/api/v1/attempts/{attempt.pk}/review/",
        {"decision": "valid", "reason": "Power cut, confirmed by phone", "resume": True},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "in_progress"
    assert taker.answer_right(paper["questions"][0]).status_code == 200


def test_clean_test_below_pass_mark_is_rejected_automatically(invited):
    ((app, taker),) = invited()
    paper = taker.ready()
    answer_all(taker, paper, right=3)  # exactly 50% is NOT "above 50%"
    r = taker.submit()
    assert r.data["status"] == "submitted"
    attempt = TestAttempt.objects.get()
    assert attempt.percent == Decimal("50.00") and attempt.review_status == "not_required"
    assert attempt.passed is False
    app.refresh_from_db()
    assert app.status == "rejected" and "50" in app.status_reason


def test_clean_test_above_pass_mark_passes(invited, django_capture_on_commit_callbacks):
    ((app, taker),) = invited()
    paper = taker.ready()
    answer_all(taker, paper, right=6)
    with django_capture_on_commit_callbacks(execute=True):
        taker.submit()
    app.refresh_from_db()
    assert app.status == "aptitude_passed" and Interview.objects.filter(application=app).exists()


# ---------------------------------------------------------------- timer and token expiry


def test_invite_token_expiry(invited):
    ((_, taker),) = invited()
    TestInvite.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    r = taker.get()
    assert r.status_code == 410 and r.data["code"] == "token_expired"
    assert taker.start().status_code == 410


def test_wrong_token_and_wrong_attempt(api, invited):
    (_, a), (_, b) = invited(2)
    a.ready()
    b.get()
    assert api().get("/api/v1/portal/tests/not-a-real-token/").status_code == 404
    r = api().post(
        f"/api/v1/portal/attempts/{a.attempt_id}/violations/",
        {"kind": "tab_switch"},
        format="json",
        HTTP_X_TEST_TOKEN=b.token,
    )
    assert r.status_code == 404 and TestAttempt.objects.get(pk=a.attempt_id).strikes == 0


def test_started_test_keeps_working_after_invite_expiry_until_deadline(invited):
    ((_, taker),) = invited()
    paper = taker.ready()
    TestInvite.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    assert taker.answer_right(paper["questions"][0]).status_code == 200


def test_server_timer_auto_submits(invited):
    ((_, taker),) = invited()
    paper = taker.ready()
    taker.answer_right(paper["questions"][0])
    TestAttempt.objects.update(deadline_at=timezone.now() - timedelta(minutes=2))
    r = taker.answer_right(paper["questions"][1])
    assert r.status_code == 409 and r.data["code"] == "time_over"
    attempt = TestAttempt.objects.get()
    assert attempt.status == "expired" and attempt.score == 1  # kept despite the refused call


def test_beat_expires_overdue_attempts(invited):
    ((_, taker),) = invited()
    taker.ready()
    TestAttempt.objects.update(deadline_at=timezone.now() - timedelta(minutes=2))
    assert engine.expire_overdue() == 1
    assert TestAttempt.objects.get().status == "expired"


# ---------------------------------------------------------------- marking and report


def test_marking_maps_shuffled_options_and_report(api, staff, invited):
    ((_, taker),) = invited()
    paper = taker.ready()
    q0, q1 = paper["questions"][:2]
    taker.answer_right(q0)
    taker.answer_wrong(q1)
    assert taker.answer(q1, 9).status_code == 400  # not an option
    taker.submit()
    attempt = TestAttempt.objects.get()
    rep = api(staff["recruiter"]).get(f"/api/v1/attempts/{attempt.pk}/report/").data
    assert rep["counts"] == {"correct": 1, "wrong": 1, "skipped": 4}
    assert rep["score"] == 1 and rep["max_score"] == 6 and rep["integrity_score"] == 100
    first = rep["questions"][0]
    assert first["result"] == "correct" and first["given"] == [1] and first["time_ms"] == 4000


def test_numeric_and_multi_answers():
    q = Question(kind="numeric", answer={"value": 12.5, "tolerance": 0.5})
    assert engine.is_correct(q, 12.9) and not engine.is_correct(q, 13.1)
    m = Question(kind="mcq_multi", answer=[0, 2])
    assert engine.is_correct(m, [2, 0]) and not engine.is_correct(m, [0])


def test_not_enough_questions(invited, apt_test):
    apt_test.counts_by_difficulty = {"hard": 5}
    apt_test.save()
    ((_, taker),) = invited()
    taker.get()
    taker.precheck()
    taker.consent()
    r = taker.start()
    assert r.status_code == 409 and r.data["code"] == "not_enough_questions"


# ---------------------------------------------------------------- question bank


def test_csv_import_all_or_nothing(api, staff):
    good = (
        "topic,difficulty,kind,text,options,answer,marks,explanation\n"
        "logical,easy,mcq_single,2+2?,3|4|5,B,1,\n"
        "logical,medium,mcq_multi,Even numbers?,1|2|3|4,B|D,2,\n"
        "quant,hard,numeric,Half of 25?,,12.5~0.1,3,\n"
    )
    bad = good + "logical,easy,mcq_single,Broken,only one,A,1,\n"
    url = "/api/v1/questions/import/"
    rec = api(staff["recruiter"])
    r = rec.post(url, {"file": SimpleUploadedFile("q.csv", bad.encode())}, format="multipart")
    assert r.status_code == 400 and r.data["errors"][0]["row"] == 5
    assert not Question.objects.exists()
    r = rec.post(url, {"file": SimpleUploadedFile("q.csv", good.encode())}, format="multipart")
    assert r.status_code == 201 and r.data["created"] == 3
    multi = Question.objects.get(kind="mcq_multi")
    assert multi.answer == [1, 3] and multi.marks == 2
    assert Question.objects.get(kind="numeric").answer == {"value": 12.5, "tolerance": 0.1}


def test_question_validation(api, staff):
    r = api(staff["recruiter"]).post(
        "/api/v1/questions/",
        {
            "topic": "x",
            "difficulty": "easy",
            "kind": "mcq_single",
            "text": "?",
            "options": ["a", "b"],
            "answer": [0, 1],
        },
        format="json",
    )
    assert r.status_code == 400 and "answer" in r.data["fields"]


# ---------------------------------------------------------------- isolation


def test_other_company_cannot_see_or_review(api, company_b, make_user, invited):
    ((_, taker),) = invited()
    taker.ready()
    for k in ("tab_switch", "tab_switch", "tab_switch"):
        taker.violate(k)
    attempt = TestAttempt.objects.get()
    b = api(make_user(company_b, "HR Manager"))
    assert b.get("/api/v1/attempts/").data["results"] == []
    assert b.get("/api/v1/proctoring/review-queue/").data["results"] == []
    assert b.get("/api/v1/questions/").data["results"] == []
    r = b.post(
        f"/api/v1/attempts/{attempt.pk}/review/",
        {"decision": "valid", "reason": "x"},
        format="json",
    )
    assert r.status_code == 404


def test_candidate_cannot_open_staff_review(api, company_a, make_user):
    cand = make_user(company_a, "Candidate", user_type="candidate")
    assert api(cand).get("/api/v1/proctoring/review-queue/").status_code == 403
