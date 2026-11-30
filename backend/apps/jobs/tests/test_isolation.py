"""Two companies never see each other's jobs data (rule 1, acceptance test 10)."""

import pytest

from apps.jobs.models import HiringCost, JobFeed, Source
from apps.jobs.services.applications import Consent, submit_application
from apps.platform.models import Team

from .conftest import JOB_FIELDS

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(company_a, company_b, make_user, make_job):
    a, b = make_user(company_a, "Admin"), make_user(company_b, "Admin")
    job_a = make_job(company_a, a)
    job_b = make_job(company_b, b, title="Globex Tester")
    app_a = submit_application(
        company_a,
        job_a,
        full_name="Kavya Ramesh",
        email="kavya.r@example.test",
        cv=None,
        consent=Consent(basis="applicant_form"),
        notify_candidate=False,
    ).application
    cost_a = HiringCost.objects.create(
        company=company_a, job=job_a, amount=5000, spent_on="2026-11-01"
    )
    feed_a = JobFeed.objects.create(company=company_a, name="Naukri", token="tok-a")
    return {
        "a": a,
        "b": b,
        "job_a": job_a,
        "job_b": job_b,
        "app_a": app_a,
        "cost_a": cost_a,
        "feed_a": feed_a,
    }


@pytest.mark.parametrize(
    "url,key",
    [
        ("/api/v1/jobs/", "job_a"),
        ("/api/v1/applications/", "app_a"),
        ("/api/v1/hiring-costs/", "cost_a"),
        ("/api/v1/job-feeds/", "feed_a"),
    ],
)
def test_lists_and_details_are_company_scoped(api, world, url, key):
    obj = world[key]
    ids_a = {x["id"] for x in api(world["a"]).get(url).data["results"]}
    ids_b = {x["id"] for x in api(world["b"]).get(url).data["results"]}
    assert obj.pk in ids_a and obj.pk not in ids_b
    assert api(world["b"]).get(f"{url}{obj.pk}/").status_code == 404


def test_sources_are_company_scoped(api, world, company_a, company_b):
    Source.objects.create(company=company_a, code="campus", name="Campus drive", kind="other")
    codes_b = {s["code"] for s in api(world["b"]).get("/api/v1/sources/").data["results"]}
    assert "campus" not in codes_b and "career-page" in codes_b


def test_cannot_act_on_or_link_other_company_rows(api, world, company_b):
    b = api(world["b"])
    job_a = world["job_a"]
    for action in ("hold", "close", "submit", "reopen"):
        assert (
            b.post(f"/api/v1/jobs/{job_a.pk}/{action}/", {"reason": "cancelled"}).status_code == 404
        )
    r = b.post(
        "/api/v1/hiring-costs/",
        {"job": job_a.pk, "amount": 100, "spent_on": "2026-11-02"},
        format="json",
    )
    assert r.status_code == 400 and "job" in r.data["fields"]
    team_a = Team.objects.create(company=job_a.company, name="Team A")
    r = b.post("/api/v1/jobs/", {**JOB_FIELDS, "team": team_a.pk}, format="json")
    assert r.status_code == 400 and "team" in r.data["fields"]
    r = b.post(
        "/api/v1/applications/bulk-upload/", {"job": job_a.pk, "files": []}, format="multipart"
    )
    assert r.status_code == 400
