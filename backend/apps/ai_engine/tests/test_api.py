import pytest

from apps.ai_engine import service

from .conftest import JOB, SAMPLE_CV

pytestmark = pytest.mark.django_db


def test_ai_result_endpoint_shows_reason_and_evidence(api, company_a, make_user):
    outcome = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    hr = make_user(company_a, "HR Manager")
    body = api(hr).get(f"/api/v1/ai/results/{outcome.result.pk}/").json()
    assert body["reason"] and body["evidence"] and body["prompt_version"] == "match_job/v1"


def test_ai_result_other_company_is_404(api, company_a, company_b, make_user):
    outcome = service.match_job(company_b, job=JOB, cv_text=SAMPLE_CV)
    hr = make_user(company_a, "HR Manager")
    assert api(hr).get(f"/api/v1/ai/results/{outcome.result.pk}/").status_code == 404


def test_ai_result_needs_screening_permission(api, company_a, make_user):
    outcome = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    nobody = make_user(company_a, role=None)
    assert api(nobody).get(f"/api/v1/ai/results/{outcome.result.pk}/").status_code == 403


def test_usage_endpoint(api, company_a, company_b, make_user):
    service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    service.match_job(company_b, job=JOB, cv_text=SAMPLE_CV)
    admin = make_user(company_a, "Admin")
    rows = api(admin).get("/api/v1/ai/usage/?function=match_job").json()["results"]
    assert len(rows) == 1 and rows[0]["calls"] == 1
    recruiter = make_user(company_a, "Recruiter")
    assert api(recruiter).get("/api/v1/ai/usage/").status_code == 403
