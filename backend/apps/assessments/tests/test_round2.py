"""Round 2: acceptance 6 at API level, hidden-case scoring, Judge0 failure handling,
plagiarism, review, isolation."""

import io
import json
import urllib.error
from decimal import Decimal

import pytest

from apps.assessments import judge0
from apps.assessments.models import (
    AssessmentAttempt,
    PlagiarismMatch,
    Round2Report,
    Submission,
)
from apps.assessments.services import plagiarism
from apps.platform.models import AuditLog, MessageLog, Notification

from .conftest import COPIED, GOOD, SUM_PROBLEM, VISIBLE_ONLY

pytestmark = pytest.mark.django_db
P = "/api/v1/portal"


@pytest.fixture
def library(api, staff):
    """Recruiter builds the assessment through the API: one coding task, one written task."""
    hr = api(staff["hr"])
    asm = hr.post(
        "/api/v1/assessments/",
        {"role": "python", "title": "Python Round 2", "duration_min": 60, "pass_percent": 60},
        format="json",
    ).data
    code = hr.post(
        "/api/v1/coding-problems/", {**SUM_PROBLEM, "assessment": asm["id"]}, format="json"
    )
    assert code.status_code == 201, code.data
    written = hr.post(
        "/api/v1/coding-problems/",
        {
            "assessment": asm["id"],
            "kind": "realtime",
            "title": "Slow API",
            "statement": "An API endpoint became slow after a release. How do you find the cause?",
            "order": 2,
            "weight": 1,
            "max_score": 100,
            "rubric": [
                "Measure response times and logs",
                "Check database queries and indexes",
                "Compare with the previous release",
            ],
        },
        format="json",
    )
    assert written.status_code == 201, written.data
    return asm, code.data, written.data


@pytest.fixture
def assigned(api, staff, library, round1_passed, django_capture_on_commit_callbacks):
    def _go(n=1):
        asm = library[0]
        out = []
        for app, user in round1_passed(n):
            r = api(staff["recruiter"]).post(
                "/api/v1/round2/assign/",
                {"application": app.pk, "assessment": asm["id"]},
                format="json",
            )
            assert r.status_code == 201, r.data
            out.append((app, api(user), r.data["id"]))
        return out

    return _go


def submit(me, attempt, problem, code, capture, final=True, **extra):
    url = f"{P}/submissions/{'submit' if final else 'run'}/"
    with capture(execute=True):
        r = me.post(
            url,
            {
                "attempt": attempt,
                "problem": problem["id"],
                "language_id": 71,
                "code": code,
                **extra,
            },
            format="json",
        )
    assert r.status_code == 202, r.data
    assert r.data["status"] == "queued"  # evaluated in the background (Celery)
    polled = me.get(f"{P}/submissions/{r.data['id']}/")  # the browser polls like this
    assert polled.status_code == 200
    return polled.data


def written_answer():
    return (
        "First I measure response times and read the logs for the slow endpoint. Then I "
        "check database queries and indexes with the query plan, and compare with the "
        "previous release to see what changed. For example in my project we used Django "
        "debug toolbar and found an N+1 query, added select_related and an index."
    )


# ---------------------------------------------------------------- acceptance 6


def test_round2_code_runs_scored_by_test_cases_copy_flagged(
    api, staff, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    """Acceptance 6: code runs (Judge0), scored by test cases, copied solution flagged."""
    _, code_task, written_task = library
    (app_a, me_a, att_a), (app_b, me_b, att_b) = assigned(2)
    cap = django_capture_on_commit_callbacks
    assert MessageLog.objects.filter(template__code="round2_invite").count() == 2

    st = me_a.post(f"{P}/round2/{att_a}/start/").data
    task = st["tasks"][0]
    assert [e["input"] for e in task["examples"]] == ["1 2 3", "10 -4"]  # visible only
    assert task["hidden_cases"] == 2 and "0" not in json.dumps(task["examples"][0]["input"])
    assert task["languages"][0]["id"] == 71

    run = submit(me_a, att_a, code_task, GOOD, cap, final=False, stdin="5 5")
    assert run["status"] == "done" and run["score"] is None  # Run is not scored
    assert [r.get("passed") for r in run["results"]] == [True, True, None]  # + custom input
    assert run["results"][2]["stdout"].strip() == "10"

    me_a.post(
        f"{P}/round2/{att_a}/events/", {"kind": "paste", "detail": {"chars": 40}}, format="json"
    )
    sub = submit(me_a, att_a, code_task, GOOD, cap)
    assert sub["passed"] == 4 and sub["total"] == 4 and sub["score"] == 100.0
    hidden = [r for r in sub["results"] if r["hidden"]]
    assert len(hidden) == 2 and all(set(r) == {"hidden", "passed", "verdict"} for r in hidden)
    w = submit(me_a, att_a, written_task, written_answer(), cap)
    assert w["score"] > 60
    with cap(execute=True):
        me_a.post(f"{P}/round2/{att_a}/finish/")

    # candidate B copies A's code with renamed variables and edited comments
    me_b.post(f"{P}/round2/{att_b}/start/")
    for _ in range(3):
        me_b.post(
            f"{P}/round2/{att_b}/events/",
            {"kind": "paste", "detail": {"chars": 300}},
            format="json",
        )
    sub_b = submit(me_b, att_b, code_task, COPIED, cap)
    assert sub_b["score"] == 100.0
    match = PlagiarismMatch.objects.get(submission_id=sub_b["id"])
    assert match.flagged and match.similarity == Decimal("1.000")
    submit(me_b, att_b, written_task, written_answer(), cap)
    with cap(execute=True):
        me_b.post(f"{P}/round2/{att_b}/finish/")

    rec = api(staff["recruiter"])
    rep_a = rec.get(f"/api/v1/round2/{att_a}/report/").data
    assert rep_a["report"]["passed"] is True and rep_a["report"]["score"] >= 60
    assert rep_a["report"]["summary"] and rep_a["report"]["details"]["evaluation"]["evidence"]
    assert rep_a["attempt"]["review_status"] == "not_required"
    app_a.refresh_from_db()
    assert app_a.status == "round2_passed"

    rep_b = rec.get(f"/api/v1/round2/{att_b}/report/").data
    kinds = {f["kind"] for f in rep_b["report"]["details"]["flags"]}
    assert kinds == {"plagiarism", "copy_paste"}
    assert rep_b["attempt"]["review_status"] == "pending"
    assert rep_b["submissions"][0]["plagiarism_flagged"] is True
    app_b.refresh_from_db()
    assert app_b.status == "round1_passed"  # waits for a person
    assert Notification.objects.filter(kind="round2_review", user=staff["recruiter"]).exists()
    pl = rec.get(f"/api/v1/submissions/{sub_b['id']}/plagiarism/").data["results"]
    assert pl[0]["flagged"] and pl[0]["other_candidate"] == app_a.candidate_id

    url = f"/api/v1/round2/{att_b}/review/"
    assert rec.post(url, {"decision": "fail"}, format="json").status_code == 400
    r = rec.post(
        url, {"decision": "fail", "reason": "Code identical to another candidate"}, format="json"
    )
    assert r.status_code == 200
    app_b.refresh_from_db()
    assert app_b.status == "rejected" and "identical" in app_b.status_reason
    assert AuditLog.objects.filter(action="round2.review").exists()


# ---------------------------------------------------------------- scoring


def test_hidden_cases_decide_the_score(
    api, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((_, me, att),) = assigned(1)
    me.post(f"{P}/round2/{att}/start/")
    run = submit(me, att, code_task, VISIBLE_ONLY, django_capture_on_commit_callbacks, final=False)
    assert all(r["passed"] for r in run["results"])  # looks perfect on the examples
    sub = submit(me, att, code_task, VISIBLE_ONLY, django_capture_on_commit_callbacks)
    assert sub["passed"] == 2 and sub["total"] == 4
    assert sub["score"] == pytest.approx(100 * 2 / 6, abs=0.01)  # visible weights 1+1 of 6


def test_weighted_percent_and_pass_mark(
    api, staff, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, written_task = library
    ((app, me, att),) = assigned(1)
    cap = django_capture_on_commit_callbacks
    me.post(f"{P}/round2/{att}/start/")
    submit(me, att, code_task, VISIBLE_ONLY, cap)  # 33.33 of 100, task weight 3
    with cap(execute=True):
        me.post(f"{P}/round2/{att}/finish/")  # written task not answered: 0, weight 1
    attempt = AssessmentAttempt.objects.get(pk=att)
    assert attempt.percent == Decimal("25.00")  # (0.3333*3 + 0*1) / 4
    assert attempt.passed is False and attempt.review_status == "pending"
    app.refresh_from_db()
    assert app.status == "round1_passed"  # a recruiter decides the rejection


def test_last_submit_counts(
    api, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((_, me, att),) = assigned(1)
    cap = django_capture_on_commit_callbacks
    me.post(f"{P}/round2/{att}/start/")
    submit(me, att, code_task, GOOD, cap)
    submit(me, att, code_task, VISIBLE_ONLY, cap)
    with cap(execute=True):
        me.post(f"{P}/round2/{att}/finish/")
    rep = Round2Report.objects.get(attempt_id=att)
    assert rep.details["tasks"][0]["score"] == pytest.approx(33.33, abs=0.01)


# ---------------------------------------------------------------- Judge0 failures


def test_judge0_down_is_not_a_zero(
    api, staff, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((app, me, att),) = assigned(1)
    cap = django_capture_on_commit_callbacks
    me.post(f"{P}/round2/{att}/start/")
    fake_judge0.down = True
    sub = submit(me, att, code_task, GOOD, cap)
    assert sub["status"] == "error" and sub["score"] is None
    assert "try again" in sub["error"]
    fake_judge0.down = False
    ok = submit(me, att, code_task, GOOD, cap)  # the candidate can simply submit again
    assert ok["score"] == 100.0


def test_judge0_internal_error_flags_report_for_review(
    api, staff, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((app, me, att),) = assigned(1)
    cap = django_capture_on_commit_callbacks
    me.post(f"{P}/round2/{att}/start/")
    fake_judge0.internal_error = True
    assert submit(me, att, code_task, GOOD, cap)["status"] == "error"
    with cap(execute=True):
        me.post(f"{P}/round2/{att}/finish/")
    rep = Round2Report.objects.get(attempt_id=att)
    assert {"kind": "runner_error", "count": 1} in rep.details["flags"]
    assert AssessmentAttempt.objects.get(pk=att).review_status == "pending"


def test_client_transport_errors_and_timeouts(settings, monkeypatch):
    def refused(req, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(judge0.urllib.request, "urlopen", refused)
    with pytest.raises(judge0.Judge0Unavailable):
        judge0.run_cases("print(1)", 71, [judge0.CaseRun("", "1")])

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def slow(req, timeout):
        if req.get_method() == "POST":
            return Resp(json.dumps([{"token": "t1"}]).encode())
        return Resp(json.dumps({"submissions": [{"token": "t1", "status": {"id": 2}}]}).encode())

    monkeypatch.setattr(judge0.urllib.request, "urlopen", slow)
    settings.JUDGE0_POLL_TIMEOUT_S = 0.2
    with pytest.raises(judge0.Judge0Unavailable, match="did not finish"):
        judge0.run_cases("print(1)", 71, [judge0.CaseRun("", "1")], poll_every=0.05)


def test_limits_and_languages(settings, fake_judge0):
    settings.JUDGE0_CGROUPS = False
    assert 62 not in judge0.available_languages() and 71 in judge0.available_languages()
    with pytest.raises(ValueError):
        judge0.run_cases("class Main{}", 62, [judge0.CaseRun("", "")])
    judge0.run_cases("print(1)", 71, [judge0.CaseRun("", "1")], cpu_s=60, memory_kb=10**7)
    sent = next(iter(fake_judge0.subs.values()))
    assert sent["cpu_time_limit"] == 5.0 and sent["memory_limit"] == 256000
    assert sent["enable_per_process_and_thread_time_limit"] is True
    settings.JUDGE0_CGROUPS = True
    assert 62 in judge0.available_languages()


# ---------------------------------------------------------------- plagiarism


def test_plagiarism_similarity():
    assert plagiarism.similarity(GOOD, GOOD) == 1.0
    assert plagiarism.similarity(GOOD, COPIED) == 1.0  # renamed + new comment
    different = (
        "import sys\nprint(sum(map(int, sys.stdin.read().split())))\n"
        "def unused(a, b):\n    return [a * b for _ in range(10) if a > b]\n"
    )
    assert plagiarism.similarity(GOOD, different) < 0.3
    assert plagiarism.tokens('x = "hi" # c\ny = 42') == ["V", "=", "S", "V", "=", "N"]


def test_same_candidate_resubmitting_is_not_plagiarism(
    api, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((_, me, att),) = assigned(1)
    me.post(f"{P}/round2/{att}/start/")
    submit(me, att, code_task, GOOD, django_capture_on_commit_callbacks)
    submit(me, att, code_task, GOOD, django_capture_on_commit_callbacks)
    assert not PlagiarismMatch.objects.exists()


# ---------------------------------------------------------------- rules + isolation


def test_assign_rules_and_one_run_at_a_time(api, staff, library, round1_passed):
    ((app, _),) = round1_passed(1)
    app.status = "round1_scheduled"
    app.save()
    r = api(staff["recruiter"]).post(
        "/api/v1/round2/assign/",
        {"application": app.pk, "assessment": library[0]["id"]},
        format="json",
    )
    assert r.status_code == 409 and r.data["code"] == "not_eligible"


def test_coding_task_needs_hidden_case_and_written_needs_rubric(api, staff, library):
    hr = api(staff["hr"])
    no_hidden = {
        **SUM_PROBLEM,
        "assessment": library[0]["id"],
        "test_cases": [c for c in SUM_PROBLEM["test_cases"] if not c["is_hidden"]],
    }
    assert hr.post("/api/v1/coding-problems/", no_hidden, format="json").status_code == 400
    r = hr.post(
        "/api/v1/coding-problems/",
        {"assessment": library[0]["id"], "kind": "project", "title": "x", "statement": "y"},
        format="json",
    )
    assert r.status_code == 400 and "rubric" in r.data["fields"]


def test_candidates_cannot_see_each_other_or_hidden_cases(
    api, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    (_, me_a, att_a), (_, me_b, att_b) = assigned(2)
    me_a.post(f"{P}/round2/{att_a}/start/")
    sub = submit(me_a, att_a, code_task, GOOD, django_capture_on_commit_callbacks)
    assert me_b.get(f"{P}/round2/{att_a}/").status_code == 404
    assert me_b.get(f"{P}/submissions/{sub['id']}/").status_code == 404
    r = me_b.post(
        f"{P}/submissions/submit/",
        {"attempt": att_a, "problem": code_task["id"], "language_id": 71, "code": GOOD},
        format="json",
    )
    assert r.status_code == 404
    assert me_a.get("/api/v1/coding-problems/").status_code == 403  # staff screen


def test_other_company_sees_nothing(
    api, company_b, make_user, library, assigned, fake_judge0, django_capture_on_commit_callbacks
):
    _, code_task, _ = library
    ((_, me, att),) = assigned(1)
    me.post(f"{P}/round2/{att}/start/")
    sub = submit(me, att, code_task, GOOD, django_capture_on_commit_callbacks)
    b = api(make_user(company_b, "HR Manager"))
    assert b.get("/api/v1/round2/").data["results"] == []
    assert b.get("/api/v1/assessments/").data["results"] == []
    assert b.get("/api/v1/coding-problems/").data["results"] == []
    assert b.get(f"/api/v1/round2/{att}/report/").status_code == 404
    assert b.get(f"/api/v1/submissions/{sub['id']}/plagiarism/").status_code == 404
    assert Submission.objects.count() == 1
