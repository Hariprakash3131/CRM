"""Job approval state machine (brief §5) and who may do what (rule 2)."""

import pytest

from apps.jobs.models import Job, JobApproval
from apps.platform.models import AuditLog, Notification

from .conftest import JOB_FIELDS

pytestmark = pytest.mark.django_db

URL = "/api/v1/jobs/"


def create(api, user, **over):
    body = {
        **JOB_FIELDS,
        "rounds": [
            {"round_type": "aptitude", "order": 1, "pass_mark": 50},
            {"round_type": "ai_interview", "order": 2, "pass_mark": 60},
            {"round_type": "hr_interview", "order": 3},
        ],
        **over,
    }
    return api(user).post(URL, body, format="json")


def test_recruiter_creates_hr_approves_and_job_is_published(api, staff):
    rec, hr = staff["recruiter"], staff["hr"]
    r = create(api, rec)
    assert r.status_code == 201, r.data
    job = r.data
    assert job["status"] == "draft" and job["slug"] == "python-developer"
    assert job["owner"] == rec.pk and job["career_url"] is None
    assert [x["round_type"] for x in job["rounds"]] == ["aptitude", "ai_interview", "hr_interview"]

    r = api(rec).post(f"{URL}{job['id']}/submit/")
    assert r.status_code == 200 and r.data["status"] == "pending_approval"

    # the recruiter has no jobs.approve
    assert api(rec).post(f"{URL}{job['id']}/approve/").status_code == 403

    r = api(hr).post(f"{URL}{job['id']}/approve/", {"comment": "Looks good"}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["status"] == "open" and r.data["approved_by"] == hr.pk
    assert r.data["published_at"] and r.data["career_url"].endswith(
        "/careers/acme-staffing/jobs/python-developer"
    )
    approval = JobApproval.objects.get(job_id=job["id"])
    assert approval.decision == "approved" and approval.approver == hr
    actions = list(
        AuditLog.objects.filter(object_type="job", object_id=str(job["id"])).values_list(
            "action", flat=True
        )
    )
    assert {"job.create", "job.submitted", "job.approved"} <= set(actions)
    assert Notification.objects.filter(user=rec, kind="job_approval").exists()


def test_reject_needs_a_comment_and_returns_to_draft(api, staff, make_job):
    job = make_job(staff["hr"].company, staff["recruiter"], status="pending_approval")
    hr = api(staff["hr"])
    r = hr.post(f"{URL}{job.pk}/reject/", {"comment": ""}, format="json")
    assert r.status_code == 400 and r.data["code"] in ("validation_error", "reason_required")
    r = hr.post(f"{URL}{job.pk}/reject/", {"comment": "Add the salary band"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "draft"
    assert JobApproval.objects.get(job=job).comment == "Add the salary band"


def test_pending_job_is_frozen_and_status_is_read_only(api, staff, make_job):
    rec = staff["recruiter"]
    job = make_job(rec.company, rec, status="pending_approval")
    r = api(rec).patch(f"{URL}{job.pk}/", {"title": "Changed"}, format="json")
    assert r.status_code == 409 and r.data["code"] == "job_locked"

    draft = make_job(rec.company, rec, status="draft", title="Data Analyst")
    r = api(rec).patch(f"{URL}{draft.pk}/", {"status": "open", "openings": 3}, format="json")
    assert r.status_code == 200
    draft.refresh_from_db()
    assert draft.status == "draft" and draft.openings == 3  # status ignored


@pytest.mark.parametrize(
    "start,action,body,code",
    [
        ("draft", "approve", {}, "not_pending"),
        ("draft", "hold", {}, "invalid_transition"),
        ("draft", "reopen", {}, "invalid_transition"),
        ("open", "submit", {}, "invalid_transition"),
        ("open", "reopen", {}, "invalid_transition"),
        ("draft", "close", {"reason": "filled"}, "invalid_reason"),
    ],
)
def test_invalid_transitions_are_refused(api, staff, make_job, start, action, body, code):
    job = make_job(staff["hr"].company, staff["hr"], status=start)
    r = api(staff["hr"]).post(f"{URL}{job.pk}/{action}/", body, format="json")
    assert r.status_code in (400, 409) and r.data["code"] == code
    job.refresh_from_db()
    assert job.status == start


def test_hold_reopen_close_and_closed_is_final(api, staff, make_job):
    hr = api(staff["hr"])
    job = make_job(staff["hr"].company, staff["hr"])
    assert (
        hr.post(f"{URL}{job.pk}/hold/", {"reason": "Budget review"}, format="json").data["status"]
        == "on_hold"
    )
    assert hr.post(f"{URL}{job.pk}/reopen/").data["status"] == "open"
    r = hr.post(f"{URL}{job.pk}/close/", {"reason": "filled"}, format="json")
    assert r.data["status"] == "closed" and r.data["close_reason"] == "filled"
    assert hr.post(f"{URL}{job.pk}/reopen/").status_code == 409
    assert hr.patch(f"{URL}{job.pk}/", {"openings": 5}, format="json").status_code == 409


def test_draft_can_be_cancelled(api, staff, make_job):
    job = make_job(staff["hr"].company, staff["hr"], status="draft")
    r = api(staff["hr"]).post(f"{URL}{job.pk}/close/", {"reason": "cancelled"}, format="json")
    assert r.status_code == 200 and r.data["close_reason"] == "cancelled"


def test_incomplete_job_cannot_be_submitted(api, staff):
    r = create(api, staff["recruiter"], skills=[])
    r = api(staff["recruiter"]).post(f"{URL}{r.data['id']}/submit/")
    assert r.status_code == 400 and r.data["code"] == "job_incomplete"
    assert set(r.data["fields"]) == {"skills"}


def test_job_validation(api, staff):
    r = create(api, staff["recruiter"], salary_min=900000, salary_max=500000)
    assert r.status_code == 400 and "salary_max" in r.data["fields"]
    r = create(
        api,
        staff["recruiter"],
        screening_weights={"skills": 50, "experience": 50, "projects": 0, "qualification": 0},
    )
    assert r.status_code == 400 and "screening_weights" in r.data["fields"]
    r = create(
        api,
        staff["recruiter"],
        rounds=[
            {"round_type": "aptitude", "order": 1},
            {"round_type": "round2", "order": 1},
        ],
    )
    assert r.status_code == 400 and "rounds" in r.data["fields"]


def test_rounds_endpoint(api, staff, make_job):
    rec = staff["recruiter"]
    job = make_job(rec.company, rec, status="draft")
    url = f"{URL}{job.pk}/rounds/"
    body = {"rounds": [{"round_type": "round2", "order": 1, "pass_mark": 60}]}
    r = api(rec).put(url, body, format="json")
    assert r.status_code == 200 and r.data["rounds"][0]["pass_mark"] == 60
    assert api(rec).get(url).data["rounds"][0]["round_type"] == "round2"
    bad = {"rounds": [{"round_type": "round2", "order": 1, "pass_mark": 120}]}
    assert api(rec).put(url, bad, format="json").status_code == 400


def test_slug_is_unique_per_company(api, staff, make_job):
    make_job(staff["hr"].company, staff["hr"])
    r = create(api, staff["recruiter"])
    assert r.data["slug"] == "python-developer-2"


def test_recruiter_sees_only_own_jobs(api, staff, make_job):
    company = staff["hr"].company
    mine = make_job(company, staff["recruiter"], title="Mine")
    theirs = make_job(company, staff["recruiter2"], title="Theirs")
    ids = {j["id"] for j in api(staff["recruiter"]).get(URL).data["results"]}
    assert mine.pk in ids and theirs.pk not in ids
    assert api(staff["recruiter"]).get(f"{URL}{theirs.pk}/").status_code == 404
    hr_ids = {j["id"] for j in api(staff["hr"]).get(URL).data["results"]}
    assert {mine.pk, theirs.pk} <= hr_ids


def test_only_empty_drafts_can_be_deleted(api, staff, make_job):
    company = staff["admin"].company
    draft = make_job(company, staff["admin"], status="draft", title="Draft")
    live = make_job(company, staff["admin"], title="Live")
    assert api(staff["admin"]).delete(f"{URL}{live.pk}/").status_code == 409
    assert api(staff["admin"]).delete(f"{URL}{draft.pk}/").status_code == 204
    assert not Job.objects.filter(pk=draft.pk).exists()


# ---------------------------------------------------------------- client approval


def test_client_approves_own_job_only(api, staff, client_user, make_job):
    client, cuser = client_user
    company = staff["hr"].company
    theirs = make_job(company, staff["recruiter"], status="pending_approval", client=client)
    other = make_job(company, staff["recruiter"], status="pending_approval", title="In-house")

    listed = {j["id"] for j in api(cuser).get(URL).data["results"]}
    assert listed == {theirs.pk}
    assert api(cuser).post(f"{URL}{other.pk}/approve/").status_code == 404
    r = api(cuser).post(f"{URL}{theirs.pk}/approve/", {"comment": "OK from client"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "open"
    assert JobApproval.objects.get(job=theirs).approver == cuser


def test_client_cannot_create_or_change_jobs(api, staff, client_user, make_job):
    _, cuser = client_user
    job = make_job(staff["hr"].company, staff["hr"], status="draft")
    r = api(cuser).post(URL, JOB_FIELDS, format="json")
    assert r.status_code == 403 and r.data["code"] == "wrong_portal"
    assert api(cuser).post(f"{URL}{job.pk}/submit/").status_code == 403


def test_candidate_cannot_open_staff_job_api(api, company_a, make_user):
    candidate = make_user(company_a, "Candidate", user_type="candidate")
    r = api(candidate).get(URL)
    assert r.status_code == 403 and r.data["code"] == "wrong_portal"
