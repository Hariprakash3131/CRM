"""seed_demo + reporting views. The seed runs once for this module (it is slow) and is removed
afterwards; every view number is reconciled against the ORM (acceptance test 12)."""

import io
import zipfile

import pytest
from django.db import connection
from django.db.models import Count
from django.test import override_settings

from apps.analytics.views_sql import FORBIDDEN_COLUMNS, VIEWS
from apps.candidates.models import Candidate, CandidateFile, ScreeningResult
from apps.hiring.models import Offer
from apps.jobs.models import Application, Job
from apps.platform.models import Company, Role, User, UserRole
from common.storage import file_exists, read_file
from seed.demo import DEMO_COMPANIES, SeedError, purge_company, seed_demo

PASSWORD = "Demo-Fict!onal-2026"


@pytest.fixture(scope="module")
def seeded(django_db_setup, django_db_blocker, tmp_path_factory):
    root = tmp_path_factory.mktemp("blobs")
    with override_settings(LOCAL_BLOB_ROOT=str(root)), django_db_blocker.unblock():
        counts = seed_demo(password=PASSWORD)
        yield counts
        for company in Company.objects.filter(slug__in=[s for s, _ in DEMO_COMPANIES]):
            purge_company(company)


@pytest.fixture
def acme(seeded):
    return Company.objects.get(slug="acme-demo")


def view_rows(name, company):
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM `{name}` WHERE company_id = %s", [company.pk])
        cols = [c[0] for c in cursor.description]
        return [dict(zip(cols, row, strict=True)) for row in cursor.fetchall()]


@pytest.mark.django_db
def test_seed_counts(seeded, acme):
    assert Company.objects.filter(slug__in=["acme-demo", "globex-demo"]).count() == 2
    assert Job.objects.filter(company=acme).count() == 3
    assert Candidate.objects.filter(company=acme).count() == 30
    assert CandidateFile.objects.filter(company=acme, kind="cv").count() == 30
    assert seeded["questions"] >= 60 and seeded["assessments"] >= 3


@pytest.mark.django_db
@pytest.mark.parametrize("slug", ["acme-demo", "globex-demo"])
def test_users_for_every_role(seeded, slug):
    company = Company.objects.get(slug=slug)
    roles_with_users = set(
        UserRole.objects.filter(company=company).values_list("role__name", flat=True)
    )
    staff_roles = {"Super Admin", "Admin", "HR Manager", "Recruiter", "Interviewer", "Management"}
    assert staff_roles <= roles_with_users
    if slug == "acme-demo":
        assert {"Client", "Candidate"} <= roles_with_users
    assert set(Role.objects.filter(company=company).values_list("name", flat=True)) >= staff_roles


@pytest.mark.django_db
def test_demo_admin_can_log_in(seeded, client):
    response = client.post(
        "/api/v1/auth/login/", {"email": "admin@acme-demo.example.test", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["user"]["company"]["slug"] == "acme-demo"


@pytest.mark.django_db
def test_cv_files_exist_and_are_readable(seeded, acme):
    from docx import Document

    for f in CandidateFile.objects.filter(company=acme):
        assert file_exists(f.path)
        content = read_file(f.path)
        name = f.candidate.full_name
        if f.path.endswith(".pdf"):
            assert content.startswith(b"%PDF") and name.encode() in content
        else:
            assert zipfile.is_zipfile(io.BytesIO(content))
            text = "\n".join(p.text for p in Document(io.BytesIO(content)).paragraphs)
            assert name in text


@pytest.mark.django_db
def test_every_seeded_score_has_reason_and_evidence(seeded):
    results = ScreeningResult.objects.all()
    assert results.exists()
    for r in results:
        assert r.reason and r.evidence and r.ai_result_id
        assert r.ai_result.model == "seed-fake"


@pytest.mark.django_db
def test_statuses_cover_the_pipeline(seeded, acme):
    statuses = set(Application.objects.filter(company=acme).values_list("status", flat=True))
    for expected in [
        "applied",
        "shortlisted",
        "not_qualified",
        "under_integrity_review",
        "round2_passed",
        "client_approved",
        "offer_declined",
        "joined",
    ]:
        assert expected in statuses
    every = Application.objects.filter(company=acme).annotate(n=Count("status_history"))
    assert all(a.n >= 1 for a in every)


@pytest.mark.django_db
def test_sensitive_fields_encrypted_at_rest(seeded, acme):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT email, phone, current_ctc, expected_ctc FROM candidates "
            "WHERE company_id = %s",
            [acme.pk],
        )
        for row in cursor.fetchall():
            assert all(value.startswith("enc:") for value in row)
        cursor.execute("SELECT ctc, breakup FROM offers WHERE company_id = %s", [acme.pk])
        rows = cursor.fetchall()
    assert rows and all(v.startswith("enc:") for row in rows for v in row)
    assert Offer.objects.filter(company=acme).first().ctc > 0  # decrypts in Python


@pytest.mark.django_db
def test_seed_refuses_to_run_twice(seeded):
    with pytest.raises(SeedError):
        seed_demo(password=PASSWORD)


@pytest.mark.django_db
def test_seed_reset_recreates(seeded, tmp_path):
    with override_settings(LOCAL_BLOB_ROOT=str(tmp_path)):
        counts = seed_demo(password=PASSWORD, reset=True)
    assert counts["candidates"] == seeded["candidates"]
    assert User.objects.filter(email_hash__isnull=False, company__slug="acme-demo").exists()


# ----------------------------------------------------------------------------- views


@pytest.mark.django_db
@pytest.mark.parametrize("name", sorted(VIEWS))
def test_view_has_no_personal_columns(seeded, name):
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM `{name}` LIMIT 0")
        columns = {c[0] for c in cursor.description}
    assert "company_id" in columns
    assert not (columns & FORBIDDEN_COLUMNS)


@pytest.mark.django_db
def test_funnel_matches_raw_data(seeded, acme):
    rows = view_rows("vw_job_funnel", acme)
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + int(r["applications"])
    raw = dict(
        Application.objects.filter(company=acme)
        .values_list("status")
        .annotate(n=Count("id"))
        .values_list("status", "n")
    )
    assert by_status == raw


@pytest.mark.django_db
def test_hires_and_time_to_hire_match(seeded, acme):
    joined = Application.objects.filter(company=acme, status="joined")
    tth = view_rows("vw_time_to_hire", acme)
    assert {r["application_id"] for r in tth} == set(joined.values_list("id", flat=True))
    assert all(r["days_to_hire"] >= 0 for r in tth)
    sources = view_rows("vw_source_quality", acme)
    assert sum(int(r["hires"]) for r in sources) == joined.count()
    assert (
        sum(int(r["applications"]) for r in sources)
        == Application.objects.filter(company=acme, source__isnull=False).count()
    )


@pytest.mark.django_db
def test_cost_per_hire(seeded, acme):
    for row in view_rows("vw_cost_per_hire", acme):
        assert int(row["total_cost"]) == 35000  # 15 000 + 20 000 per job in the seed
        hires = Application.objects.filter(job_id=row["job_id"], status="joined").count()
        assert int(row["hires"]) == hires
        assert (row["cost_per_hire"] is None) == (hires == 0)


@pytest.mark.django_db
def test_integrity_pending_and_screening_views(seeded, acme):
    pending = view_rows("vw_integrity_pending", acme)
    assert (
        len(pending)
        == Application.objects.filter(company=acme, status="under_integrity_review").count()
        == 1
    )
    screening = view_rows("vw_screening_stats", acme)
    assert (
        sum(int(r["results"]) for r in screening)
        == ScreeningResult.objects.filter(company=acme).count()
    )


@pytest.mark.django_db
def test_views_never_mix_companies(seeded, acme):
    other = Company.objects.get(slug="globex-demo")
    acme_jobs = set(Job.objects.filter(company=acme).values_list("id", flat=True))
    assert not {r["job_id"] for r in view_rows("vw_job_funnel", other)} & acme_jobs
