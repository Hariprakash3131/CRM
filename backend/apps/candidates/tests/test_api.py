"""M3 API: override with reason, blind serializer, fake-CV flags, compare, talent pool, status,
scopes and cross-company isolation."""

from datetime import date

import pytest

from apps.candidates.models import Candidate, CandidateEducation, CvFlag, ScreeningResult
from apps.candidates.services import fake_cv
from apps.platform.models import AuditLog, MessageLog
from apps.platform.services.company_settings import update_settings

from .conftest import strong_cv, weak_cv

pytestmark = pytest.mark.django_db


@pytest.fixture
def asha(screen_job, apply_cv):
    return apply_cv(
        screen_job,
        strong_cv(),
        name="Asha Raman",
        email="asha.raman@example.test",
        phone="90000 00001",
    )


@pytest.fixture
def ravi(screen_job, apply_cv):
    return apply_cv(
        screen_job, weak_cv(), name="Ravi Kumar", email="ravi.k@example.test", phone="90000 00002"
    )


# ---------------------------------------------------------------- override (rule 4)


def test_override_needs_a_written_reason(api, staff, ravi):
    result = ScreeningResult.objects.get(application=ravi)
    url = f"/api/v1/screening-results/{result.pk}/override/"
    rec = api(staff["recruiter"])
    for body in ({"decision": "shortlisted"}, {"decision": "shortlisted", "reason": "  "}):
        r = rec.post(url, body, format="json")
        assert r.status_code == 400
    result.refresh_from_db()
    assert result.final_decision == "not_qualified" and not result.overridden_by


def test_override_with_reason_changes_status_audits_and_messages(
    api, staff, ravi, django_capture_on_commit_callbacks
):
    result = ScreeningResult.objects.get(application=ravi)
    url = f"/api/v1/screening-results/{result.pk}/override/"
    body = {"decision": "shortlisted", "reason": "Strong design portfolio for the UI part."}
    with django_capture_on_commit_callbacks(execute=True):
        r = api(staff["recruiter"]).post(url, body, format="json")
    assert r.status_code == 200, r.data
    assert r.data["decision"] == "not_qualified" and r.data["final_decision"] == "shortlisted"
    assert r.data["override_reason"] == body["reason"]
    ravi.refresh_from_db()
    assert ravi.status == "shortlisted"
    audit = AuditLog.objects.get(action="screening.override", object_id=str(result.pk))
    assert audit.reason == body["reason"] and audit.actor == staff["recruiter"]
    assert audit.changes["final_decision"] == ["not_qualified", "shortlisted"]
    assert MessageLog.objects.filter(
        related_id=ravi.pk, template__code="screening_shortlisted", channel="email"
    ).exists()
    # same decision again is refused
    again = api(staff["recruiter"]).post(url, body, format="json")
    assert again.status_code == 409 and again.data["code"] == "no_change"


def test_override_not_allowed_without_permission_or_after_screening(api, staff, asha):
    result = ScreeningResult.objects.get(application=asha)
    url = f"/api/v1/screening-results/{result.pk}/override/"
    body = {"decision": "not_qualified", "reason": "x"}
    assert api(staff["interviewer"]).post(url, body, format="json").status_code == 403
    asha.status = "aptitude_invited"
    asha.save()
    r = api(staff["hr"]).post(url, body, format="json")
    assert r.status_code == 409 and r.data["code"] == "not_overridable"


# ---------------------------------------------------------------- blind mode


def test_blind_mode_hides_identity_until_shortlisted(api, company_a, staff, asha, ravi):
    update_settings(company_a, {"screening.blind_mode": True}, staff["admin"])
    for cand in (asha.candidate, ravi.candidate):
        cand.gender, cand.date_of_birth = "female", date(1996, 3, 14)
        cand.photo_path = "photos/x.jpg"
        cand.save()
    CandidateEducation.objects.filter(candidate=ravi.candidate).delete()
    CandidateEducation.objects.create(
        company=company_a,
        candidate=ravi.candidate,
        degree="B.Des",
        institution="Hill College (fictional)",
    )

    hr = api(staff["hr"])
    rows = {c["id"]: c for c in hr.get("/api/v1/candidates/").data["results"]}
    hidden = rows[ravi.candidate_id]  # not qualified: never shortlisted
    assert hidden["blind"] is True and hidden["full_name"] == f"Candidate #{ravi.candidate_id}"
    assert hidden["email"] is None and hidden["phone"] is None
    shown = rows[asha.candidate_id]  # shortlisted: revealed
    assert shown["blind"] is False and shown["full_name"] == "Asha Raman"

    detail = hr.get(f"/api/v1/candidates/{ravi.candidate_id}/").data
    for field in ("gender", "date_of_birth", "photo_path", "email", "phone"):
        assert detail[field] is None
    assert detail["education"][0]["institution"] is None
    assert detail["education"][0]["degree"] == "B.Des"  # the degree itself is not hidden
    body = hr.get(f"/api/v1/candidates/{ravi.candidate_id}/").content.decode()
    assert "Ravi" not in body and "Hill College" not in body and "1996" not in body

    update_settings(company_a, {"screening.blind_mode": False}, staff["admin"])
    detail = hr.get(f"/api/v1/candidates/{ravi.candidate_id}/").data
    assert detail["full_name"] == "Ravi Kumar" and detail["gender"] == "female"


def test_job_level_blind_mode(api, staff, screen_job, ravi):
    screen_job.blind_mode = True
    screen_job.save()
    row = api(staff["hr"]).get("/api/v1/candidates/").data["results"][0]
    assert row["blind"] is True


# ---------------------------------------------------------------- fake CV checks


def test_impossible_dates_rule():
    today = date(2026, 11, 28)
    exp = [
        {"company": "A", "title": "Dev", "start": "2027-01", "end": None, "is_current": True},
        {"company": "B", "title": "Dev", "start": "2022-05", "end": "2021-01"},
        {"company": "C", "title": "Dev", "start": "1950-01", "end": "1955-01"},
        {"company": "D", "title": "Dev", "start": "2020-01", "end": "2021-01"},
    ]
    problems = {(p["job"], p["problem"]) for p in fake_cv.check_dates(exp, today)}
    assert ("Dev at A", "starts in the future") in problems
    assert ("Dev at B", "ends before it starts") in problems
    assert ("Dev at C", "starts before 1960") in problems
    assert not any(j == "Dev at D" for j, _ in problems)


def test_overlapping_jobs_rule():
    today = date(2026, 11, 28)
    ok = [  # one month of notice-period overlap is normal
        {"company": "A", "title": "Dev", "start": "2020-01", "end": "2022-02"},
        {"company": "B", "title": "Dev", "start": "2022-01", "is_current": True},
    ]
    assert fake_cv.check_overlaps(ok, today) == []
    bad = [
        {"company": "A", "title": "Dev", "start": "2020-01", "end": "2023-12"},
        {"company": "B", "title": "Lead", "start": "2021-06", "end": "2022-06"},
    ]
    found = fake_cv.check_overlaps(bad, today)
    assert found and found[0]["months"] == 12


def test_pipeline_flags_copied_text_and_overlaps(screen_job, apply_cv):
    lines = strong_cv(name="Same Text", email="same@example.test", phone="")
    first = apply_cv(screen_job, lines, name="Same Text", email="same@example.test")
    copy = apply_cv(screen_job, lines, name="Other Person", email="other@example.test")
    assert not CvFlag.objects.filter(candidate=first.candidate).exists()
    flag = CvFlag.objects.get(candidate=copy.candidate, kind="duplicate_text")
    assert flag.detail["other_candidate_ids"] == [first.candidate_id] and flag.status == "open"

    overlap = strong_cv(name="Over Lap", email="over@example.test") + [
        "Northwind Labs (fictional) - Lead Developer (Jan 2024 - Present)",
    ]
    overlap.insert(overlap.index("EDUCATION"), overlap.pop())
    app = apply_cv(screen_job, overlap, name="Over Lap", email="over@example.test")
    assert CvFlag.objects.filter(candidate=app.candidate, kind="overlapping_jobs").exists()


def test_cv_flag_review_needs_reason_and_is_audited(api, staff, screen_job, apply_cv):
    lines = strong_cv(name="Same Text", email="same@example.test", phone="")
    apply_cv(screen_job, lines, name="Same Text", email="same@example.test")
    apply_cv(screen_job, lines, name="Other Person", email="other@example.test")
    flag = CvFlag.objects.get(kind="duplicate_text")
    url = f"/api/v1/cv-flags/{flag.pk}/review/"
    hr = api(staff["hr"])
    assert hr.post(url, {"status": "confirmed"}, format="json").status_code == 400
    r = hr.post(url, {"status": "confirmed", "reason": "Identical to #1, copied."}, format="json")
    assert r.status_code == 200 and r.data["status"] == "confirmed"
    assert AuditLog.objects.filter(action="cv_flag.review", object_id=str(flag.pk)).exists()
    assert hr.post(url, {"status": "dismissed", "reason": "x"}, format="json").status_code == 409
    assert {f["id"] for f in hr.get("/api/v1/cv-flags/?status=open").data["results"]} == set()


# ---------------------------------------------------------------- screening, compare, timeline


def test_candidate_screening_and_timeline_endpoints(api, staff, asha):
    hr = api(staff["hr"])
    res = hr.get(f"/api/v1/candidates/{asha.candidate_id}/screening/").data["results"]
    assert res[0]["score"] >= 60 and res[0]["reason"] and res[0]["evidence"]
    assert res[0]["model"] == "fake-ai-v1" and res[0]["prompt_version"] == "match_job/v1"
    tl = hr.get(f"/api/v1/candidates/{asha.candidate_id}/timeline/").data["results"]
    assert {"screened", "cv_parsed", "applied", "status_changed"} <= {e["kind"] for e in tl}


def test_compare(api, staff, asha, ravi, company_b, make_user):
    hr = api(staff["hr"])
    ids = f"{ravi.candidate_id},{asha.candidate_id}"
    r = hr.get(f"/api/v1/candidates/compare/?ids={ids}&job={asha.job_id}")
    assert r.status_code == 200
    assert [row["candidate"]["id"] for row in r.data] == [asha.candidate_id, ravi.candidate_id]
    assert r.data[0]["screening"]["score"] > r.data[1]["screening"]["score"]
    assert hr.get(f"/api/v1/candidates/compare/?ids={asha.candidate_id}").status_code == 400
    assert hr.get("/api/v1/candidates/compare/?ids=1,2,3,4,5").status_code == 400
    outsider = Candidate.objects.create(company=company_b, full_name="Out", email="o@example.test")
    r = hr.get(f"/api/v1/candidates/compare/?ids={asha.candidate_id},{outsider.pk}")
    assert r.status_code == 404


def test_manual_status_change_needs_reason(api, staff, asha):
    url = f"/api/v1/candidates/{asha.candidate_id}/status/"
    hr = api(staff["hr"])
    assert (
        hr.post(url, {"application": asha.pk, "status": "rejected"}, format="json").status_code
        == 400
    )
    r = hr.post(
        url, {"application": asha.pk, "status": "rejected", "reason": "Role filled"}, format="json"
    )
    assert r.status_code == 200 and r.data["status"] == "rejected"
    assert AuditLog.objects.filter(action="application.status_change").exists()
    bad = {"application": asha.pk, "status": "selected", "reason": "x"}
    assert hr.post(url, bad, format="json").status_code == 400  # not a manual status


def test_recruiter_sees_candidates_of_own_jobs_only(
    api, company_a, staff, make_job, apply_cv, asha
):
    other_job = make_job(company_a, staff["recruiter2"], title="Tester")
    other = apply_cv(other_job, weak_cv(), name="Ravi Kumar", email="ravi.k@example.test")
    ids = {c["id"] for c in api(staff["recruiter"]).get("/api/v1/candidates/").data["results"]}
    assert asha.candidate_id in ids and other.candidate_id not in ids
    assert (
        api(staff["recruiter"]).get(f"/api/v1/candidates/{other.candidate_id}/").status_code == 404
    )


def test_create_candidate_rejects_duplicate_email(api, staff, asha):
    r = api(staff["recruiter"]).post(
        "/api/v1/candidates/",
        {"full_name": "A R", "email": "ASHA.RAMAN@example.test"},
        format="json",
    )
    assert r.status_code == 400 and "email" in r.data["fields"]


# ---------------------------------------------------------------- talent pool


def test_talent_pool(api, staff, asha, ravi, company_b):
    hr = api(staff["hr"])
    r = hr.post(
        "/api/v1/talent-pool/",
        {"candidate": ravi.candidate_id, "tags": ["design"], "note": "Good for UI roles"},
        format="json",
    )
    assert r.status_code == 201 and r.data["added_by"] == staff["hr"].pk
    again = hr.post("/api/v1/talent-pool/", {"candidate": ravi.candidate_id}, format="json")
    assert again.status_code == 409
    listed = hr.get("/api/v1/talent-pool/?tag=design").data["results"]
    assert [e["candidate"] for e in listed] == [ravi.candidate_id]
    outsider = Candidate.objects.create(company=company_b, full_name="Out", email="o@example.test")
    r = hr.post("/api/v1/talent-pool/", {"candidate": outsider.pk}, format="json")
    assert r.status_code == 400


# ---------------------------------------------------------------- isolation (rule 1)


@pytest.mark.parametrize(
    "url", ["/api/v1/candidates/", "/api/v1/screening-results/", "/api/v1/cv-flags/"]
)
def test_other_company_sees_nothing(api, company_b, make_user, asha, url):
    b_admin = make_user(company_b, "HR Manager")
    assert api(b_admin).get(url).data["results"] == []
    obj = {
        "/api/v1/candidates/": asha.candidate_id,
        "/api/v1/screening-results/": ScreeningResult.objects.get(application=asha).pk,
    }.get(url)
    if obj:
        assert api(b_admin).get(f"{url}{obj}/").status_code == 404
    result = ScreeningResult.objects.get(application=asha)
    r = api(b_admin).post(
        f"/api/v1/screening-results/{result.pk}/override/",
        {"decision": "not_qualified", "reason": "x"},
        format="json",
    )
    assert r.status_code == 404


def test_candidate_and_client_users_cannot_open_screening(api, company_a, make_user, client_user):
    cand_user = make_user(company_a, "Candidate", user_type="candidate")
    _, cuser = client_user
    for user in (cand_user, cuser):
        r = api(user).get("/api/v1/candidates/")
        assert r.status_code == 403 and r.data["code"] == "wrong_portal"
