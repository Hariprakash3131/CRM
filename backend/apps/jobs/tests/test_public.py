"""Public career page, apply form, duplicate check and feeds (acceptance test 1, career part)."""

import json
from xml.etree import ElementTree as ET

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.throttling import ScopedRateThrottle

from apps.candidates.models import Candidate, CandidateFile, StatusHistory, TimelineEvent
from apps.jobs.models import Application, JobFeed, Source
from apps.platform.messaging.providers import ConsoleProvider
from apps.platform.models import MessageLog
from common.storage import file_exists

from .conftest import cv_upload

pytestmark = pytest.mark.django_db

PRIVATE_KEYS = {
    "id",
    "salary_min",
    "salary_max",
    "owner",
    "owner_name",
    "team",
    "client",
    "screening_weights",
    "cutoffs",
    "blind_mode",
    "approved_by",
    "approved_at",
    "status",
    "pass_mark",
    "company_id",
    "application_count",
}


def all_keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in all_keys(v)}
    return set()


def apply(api, company, slug, *, name="Kavya Ramesh", email="kavya.r@example.test", **over):
    body = {
        "full_name": name,
        "email": email,
        "phone": over.pop("phone", "98765 43210"),
        "cv": over.pop("cv", None) or cv_upload(name, email),
        "consent_data_use": "true",
        **over,
    }
    return api().post(f"/api/v1/public/{company.slug}/jobs/{slug}/apply/", body, format="multipart")


@pytest.fixture
def jobs(company_a, company_b, make_job, make_user):
    hr = make_user(company_a, "HR Manager")
    other = make_user(company_b, "HR Manager")
    return {
        "open": make_job(company_a, hr),
        "second": make_job(company_a, hr, title="Django Developer"),
        "draft": make_job(company_a, hr, status="draft", title="Draft Role"),
        "pending": make_job(company_a, hr, status="pending_approval", title="Pending Role"),
        "hold": make_job(company_a, hr, status="on_hold", title="Held Role"),
        "b_open": make_job(company_b, other, title="Globex Tester"),
    }


# ---------------------------------------------------------------- career page


def test_career_page_lists_only_published_jobs_of_that_company(api, company_a, jobs):
    r = api().get(f"/api/v1/public/{company_a.slug}/jobs/")
    assert r.status_code == 200
    titles = {j["title"] for j in r.data["results"]}
    assert titles == {"Python Developer", "Django Developer"}
    assert set(r.data) == {"count", "next", "previous", "results"}


def test_public_endpoints_expose_no_private_data(api, company_a, jobs, client_user):
    client, _ = client_user
    jobs["open"].client = client
    jobs["open"].screening_weights = {
        "skills": 60,
        "experience": 10,
        "projects": 10,
        "qualification": 10,
        "other": 10,
    }
    jobs["open"].save()
    lst = api().get(f"/api/v1/public/{company_a.slug}/jobs/")
    one = api().get(f"/api/v1/public/{company_a.slug}/jobs/{jobs['open'].slug}/")
    feed = api().get(f"/api/v1/public/{company_a.slug}/feed.json")
    for r in (lst, one, feed):
        assert r.status_code == 200
        body = r.content.decode()
        assert not (all_keys(r.json()) & PRIVATE_KEYS), all_keys(r.json()) & PRIVATE_KEYS
        for secret in ("600000", "1200000", client.name, jobs["open"].owner.full_name):
            assert secret not in body
    assert one.data["skills"] == ["Python", "Django", "MySQL"]
    assert one.data["rounds"] == []  # no rounds on this fixture; names only when present


@pytest.mark.parametrize("key", ["draft", "pending", "hold"])
def test_unpublished_jobs_are_not_found(api, company_a, jobs, key):
    url = f"/api/v1/public/{company_a.slug}/jobs/{jobs[key].slug}/"
    assert api().get(url).status_code == 404
    r = apply(api, company_a, jobs[key].slug)
    assert r.status_code == 404 and r.data["code"] == "job_closed"


def test_other_company_job_is_not_reachable_through_this_slug(api, company_a, company_b, jobs):
    slug = jobs["b_open"].slug
    assert api().get(f"/api/v1/public/{company_a.slug}/jobs/{slug}/").status_code == 404
    assert apply(api, company_a, slug).status_code == 404
    assert api().get("/api/v1/public/no-such-company/jobs/").status_code == 404
    company_b.is_active = False
    company_b.save()
    assert api().get(f"/api/v1/public/{company_b.slug}/jobs/").status_code == 404


# ---------------------------------------------------------------- apply


def test_apply_creates_candidate_application_cv_and_ack_email(
    api, company_a, jobs, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        r = apply(api, company_a, jobs["open"].slug)
    assert r.status_code == 201, r.data
    assert r.data["reference"].startswith("APP-") and r.data["status"] == "received"

    app = Application.objects.get(job=jobs["open"])
    cand = app.candidate
    assert app.source.code == "career-page"  # status moves on: screening runs (P5)
    assert app.owner_id == jobs["open"].owner_id and app.duplicate_match == ""
    assert cand.full_name == "Kavya Ramesh" and cand.phone == "+919876543210"
    with connection.cursor() as cur:  # stored encrypted (rule 5)
        cur.execute("SELECT email, phone FROM candidates WHERE id=%s", [cand.pk])
        raw_email, raw_phone = cur.fetchone()
    assert raw_email.startswith("enc:") and "kavya" not in raw_email
    assert raw_phone.startswith("enc:")

    file = CandidateFile.objects.get(candidate=cand)
    assert file.kind == "cv" and file.mime == "application/pdf" and file_exists(file.path)
    assert StatusHistory.objects.filter(application=app).first().to_status == "applied"
    applied = TimelineEvent.objects.get(application=app, kind="applied")
    assert applied.payload["consent"]["kind"] == "data_use"
    assert applied.payload["consent"]["basis"] == "applicant_form"

    log = MessageLog.objects.get(
        related_type="application", related_id=app.pk, template__code="application_received"
    )
    assert log.status == "sent" and "Python Developer" in log.subject
    assert any("APP-" in m.body for m in ConsoleProvider.outbox)


def test_second_application_with_same_email_is_caught_as_duplicate(api, company_a, jobs):
    assert apply(api, company_a, jobs["open"].slug).status_code == 201

    # same job again → refused, nothing new written
    r = apply(api, company_a, jobs["open"].slug, name="K. Ramesh")
    assert r.status_code == 409 and r.data["code"] == "already_applied"
    assert Application.objects.filter(job=jobs["open"]).count() == 1

    # another job, same email in different case → linked to the same candidate
    r = apply(
        api, company_a, jobs["second"].slug, email="KAVYA.R@example.test", phone="91111 22222"
    )
    assert r.status_code == 201
    assert Candidate.objects.filter(company=company_a).count() == 1
    second = Application.objects.get(job=jobs["second"])
    assert second.duplicate_match == "email"
    assert TimelineEvent.objects.filter(application=second, kind="duplicate_linked").exists()
    assert second.candidate.full_name == "Kavya Ramesh"  # existing profile not overwritten


def test_same_phone_with_new_email_links_to_existing_profile(api, company_a, jobs):
    apply(api, company_a, jobs["open"].slug)
    r = apply(api, company_a, jobs["second"].slug, email="kavya.new@example.test")
    assert r.status_code == 201
    app = Application.objects.get(job=jobs["second"])
    assert (
        app.duplicate_match == "phone" and Candidate.objects.filter(company=company_a).count() == 1
    )
    note = TimelineEvent.objects.get(application=app, kind="duplicate_linked").payload["notes"][0]
    assert "kavya.new" not in note  # masked


def test_same_email_and_phone(api, company_a, jobs):
    apply(api, company_a, jobs["open"].slug)
    apply(api, company_a, jobs["second"].slug)
    assert Application.objects.get(job=jobs["second"]).duplicate_match == "email_phone"


def test_duplicates_are_per_company(api, company_a, company_b, jobs):
    apply(api, company_a, jobs["open"].slug)
    r = apply(api, company_b, jobs["b_open"].slug)
    assert r.status_code == 201
    b_app = Application.objects.get(job=jobs["b_open"])
    assert b_app.duplicate_match == "" and b_app.candidate.company_id == company_b.pk


def test_apply_validation(api, company_a, jobs):
    slug = jobs["open"].slug
    r = apply(api, company_a, slug, consent_data_use="false")
    assert r.status_code == 400 and "consent_data_use" in r.data["fields"]
    fake = SimpleUploadedFile("cv.pdf", b"hello, not a pdf", content_type="application/pdf")
    r = apply(api, company_a, slug, cv=fake)
    assert r.status_code == 400 and "cv" in r.data["fields"]
    exe = SimpleUploadedFile("cv.exe", b"MZ....", content_type="application/octet-stream")
    assert apply(api, company_a, slug, cv=exe).status_code == 400
    r = apply(api, company_a, slug, phone="12")
    assert r.status_code == 400 and "phone" in r.data["fields"]
    assert not Application.objects.exists() and not Candidate.objects.exists()


def test_source_from_feed_link_and_referral(api, company_a, jobs):
    apply(api, company_a, jobs["open"].slug, source="naukri")
    assert Application.objects.get(job=jobs["open"]).source.code == "naukri"
    apply(
        api,
        company_a,
        jobs["second"].slug,
        email="arun.v@example.test",
        phone="91234 56780",
        name="Arun Vel",
        referred_by="Priya (employee)",
    )
    ref = Application.objects.get(job=jobs["second"])
    assert ref.source.code == "referral" and ref.referred_by == "Priya (employee)"


def test_apply_is_throttled(api, company_a, jobs, monkeypatch):
    from django.core.cache import cache

    cache.clear()
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {"public_read": "100/min", "public_apply": "2/hour"}
    )
    codes = [
        apply(
            api, company_a, jobs["open"].slug, email=f"p{i}@example.test", phone=f"9000000{i:03d}"
        ).status_code
        for i in range(3)
    ]
    assert codes == [201, 201, 429]
    cache.clear()


# ---------------------------------------------------------------- feeds


def test_xml_and_json_feeds(api, company_a, jobs):
    r = api().get(f"/api/v1/public/{company_a.slug}/feed.xml")
    assert r.status_code == 200 and r["Content-Type"].startswith("application/xml")
    root = ET.fromstring(r.content)
    titles = {j.findtext("title") for j in root.findall("job")}
    assert titles == {"Python Developer", "Django Developer"}
    one = root.find("job")
    assert one.find("skills/skill") is not None and "salary" not in r.content.decode()
    assert one.findtext("apply_url").endswith("/apply?source=career-page")

    data = json.loads(api().get(f"/api/v1/public/{company_a.slug}/feed.json").content)
    assert len(data["jobs"]) == 2


def test_feed_token_sets_source_and_bad_token_404(api, company_a, jobs):
    naukri = Source.objects.get(company=company_a, code="naukri")
    feed = JobFeed.objects.create(
        company=company_a, name="Naukri", token="tok-naukri-123", source=naukri
    )
    r = api().get(f"/api/v1/public/{company_a.slug}/feed.json?feed={feed.token}")
    assert all(j["apply_url"].endswith("?source=naukri") for j in r.json()["jobs"])
    assert api().get(f"/api/v1/public/{company_a.slug}/feed.xml?feed=wrong").status_code == 404
    feed.is_active = False
    feed.save()
    assert (
        api().get(f"/api/v1/public/{company_a.slug}/feed.json?feed={feed.token}").status_code == 404
    )
