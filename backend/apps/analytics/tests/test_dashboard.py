"""Acceptance 12: dashboard numbers match the data; Excel / PDF export.

The dashboard reads only the vw_* views (as crm_report in production; the test alias mirrors
the test database). Every number is recomputed here independently, in Python from the base
tables via the ORM, on the full seed — then again with each filter."""

import io
import statistics
import zipfile
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from django.db import connections
from django.db.models import Sum
from django.test import override_settings
from django.utils import timezone

from apps.aptitude.models import TestAttempt
from apps.assessments.models import AssessmentAttempt
from apps.candidates.models import ScreeningResult, StatusHistory
from apps.hiring.models import Offer
from apps.interviews.models import Interview
from apps.jobs.models import Application, HiringCost, Job
from apps.platform.models import AuditLog, Company, MessageLog, User
from common.hashing import email_hash
from common.statuses import MAIN_FLOW
from seed.demo import DEMO_COMPANIES, purge_company, seed_demo

pytestmark = pytest.mark.django_db(databases=["default", "reporting"])
IST = ZoneInfo("Asia/Kolkata")
PASSWORD = "Demo-Fict!onal-2026"


@pytest.fixture(scope="module")
def seeded(django_db_setup, django_db_blocker, tmp_path_factory):
    root = tmp_path_factory.mktemp("blobs")
    with override_settings(LOCAL_BLOB_ROOT=str(root)), django_db_blocker.unblock():
        seed_demo(password=PASSWORD)
        yield
        for company in Company.objects.filter(slug__in=[s for s, _ in DEMO_COMPANIES]):
            purge_company(company)


@pytest.fixture
def acme(seeded):
    return Company.objects.get(slug="acme-demo")


def demo_user(acme, key):
    return User.objects.get(company=acme, email_hash=email_hash(f"{key}@acme-demo.example.test"))


def ist(dt):
    return dt.astimezone(IST).date() if dt else None


def rate(part, whole):
    return round(100 * part / whole, 2) if whole else None


def avg(values):
    values = [float(v) for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


# ---------------------------------------------------------------- independent expectations


def expected(
    company, *, job=None, recruiter=None, source=None, client=None, d1=None, d2=None, today=None
):
    apps = Application.objects.filter(company=company).select_related("job")
    if job:
        apps = apps.filter(job_id=job)
    if recruiter:
        apps = apps.filter(owner_id=recruiter)
    if source:
        apps = apps.filter(source_id=source)
    if client:
        apps = apps.filter(job__client_id=client)
    apps = list(apps)

    def in_range(d):
        if not d1 and not d2:
            return True  # no date filter: every row counts, dated or not
        return d is not None and (not d1 or d >= d1) and (not d2 or d <= d2)

    ids = {a.pk for a in apps}
    applied = {a.pk: ist(a.applied_at) for a in apps}
    period_ids = {i for i in ids if in_range(applied[i])}

    reached = {s: set() for s in MAIN_FLOW}
    for h in StatusHistory.objects.filter(application_id__in=period_ids):
        if h.to_status in reached:
            reached[h.to_status].add(h.application_id)

    atts = [
        t
        for t in TestAttempt.objects.filter(
            invite__application_id__in=ids,
            status__in=["submitted", "frozen", "terminated", "expired"],
        )
        if in_range(ist(t.submitted_at))
    ]
    passed = sum(1 for t in atts if t.passed is True)
    failed = sum(1 for t in atts if t.passed is False)
    screening = [
        s.score
        for s in ScreeningResult.objects.filter(application_id__in=ids)
        if in_range(ist(s.created_at))
    ]
    round1 = [
        i.score
        for i in Interview.objects.filter(
            application_id__in=ids, round="round1", score__isnull=False
        )
        if in_range(ist(i.scheduled_at))
    ]
    round2 = [
        a.percent
        for a in AssessmentAttempt.objects.filter(application_id__in=ids, percent__isnull=False)
        if in_range(ist(a.submitted_at))
    ]
    offers = [o for o in Offer.objects.filter(application_id__in=ids) if in_range(ist(o.sent_at))]
    joined_at = {
        h.application_id: h.created_at
        for h in StatusHistory.objects.filter(application_id__in=ids, to_status="joined").order_by(
            "created_at"
        )
    }
    hires = {i: t for i, t in joined_at.items() if in_range(ist(t))}
    days = []
    for i, t in hires.items():
        a = next(x for x in apps if x.pk == i)
        days.append(_datediff(t, a.applied_at))
    costs = HiringCost.objects.filter(company=company)
    if job:
        costs = costs.filter(job_id=job)
    if source:
        costs = costs.filter(source_id=source)
    if recruiter:
        costs = costs.filter(job__owner_id=recruiter)
    if client:
        costs = costs.filter(job__client_id=client)
    costs = [c for c in costs if in_range(c.spent_on)]
    total_cost = sum(c.amount for c in costs)

    jobs = Job.objects.filter(company=company, status="open")
    if job:
        jobs = jobs.filter(pk=job)
    if recruiter:
        jobs = jobs.filter(owner_id=recruiter)
    if client:
        jobs = jobs.filter(client_id=client)
    # jobs carry no source, so the source filter does not narrow open jobs
    today = today or timezone.localdate()
    week = today - timedelta(days=6)
    interviews_today = Interview.objects.filter(application_id__in=ids).exclude(status="cancelled")
    integrity = [
        t
        for t in TestAttempt.objects.filter(invite__application_id__in=ids, review_status="pending")
        if in_range(ist(t.submitted_at))
    ]
    return {
        "open_jobs": jobs.count(),
        "open_positions": jobs.aggregate(n=Sum("openings"))["n"] or 0,
        "applications_today": sum(1 for d in applied.values() if d == today),
        "applications_week": sum(1 for d in applied.values() if d and week <= d <= today),
        "applications": len(period_ids),
        "funnel": [{"stage": s, "applications": len(reached[s])} for s in MAIN_FLOW],
        "shortlist_rate": rate(len(reached["shortlisted"]), len(reached["screened"])),
        "aptitude_pass_rate": rate(passed, passed + failed),
        "average_scores": {
            "screening": avg(screening),
            "aptitude": avg(t.percent for t in atts),
            "round1": avg(round1),
            "round2": avg(round2),
        },
        "interviews_today": sum(1 for i in interviews_today if ist(i.scheduled_at) == today),
        "offers": {
            "sent": sum(
                1 for o in offers if o.status in ("sent", "accepted", "declined", "expired")
            ),
            "accepted": sum(1 for o in offers if o.status == "accepted"),
            "declined": sum(1 for o in offers if o.status == "declined"),
            "expired": sum(1 for o in offers if o.status == "expired"),
        },
        "joinings": len(hires),
        "time_to_hire_days": {
            "average": round(sum(days) / len(days), 1) if days else None,
            "median": float(statistics.median(days)) if days else None,
        },
        "cost_per_hire": {
            "total_cost": total_cost,
            "hires": len(hires),
            "cost_per_hire": round(total_cost / len(hires)) if hires else None,
        },
        "integrity_flags_pending": len(integrity),
    }


def _writer():
    """A plain autocommit MySQL connection as the test database user (crm_migrate)."""
    import os

    import MySQLdb

    cfg = connections["default"].settings_dict
    conn = MySQLdb.connect(
        host=cfg["HOST"],
        port=int(cfg["PORT"]),
        user=os.environ["DB_USER"],
        passwd=os.environ["DB_PASSWORD"],
        db=cfg["NAME"],
        charset="utf8mb4",
    )
    conn.autocommit(True)
    return conn


def _datediff(a, b) -> int:
    """MySQL DATEDIFF on UTC timestamps: calendar days between the UTC dates."""
    return (a.astimezone(ZoneInfo("UTC")).date() - b.astimezone(ZoneInfo("UTC")).date()).days


def compare(got, want):
    for key, value in want.items():
        assert got[key] == value, f"{key}: dashboard {got[key]!r} != data {value!r}"


# ---------------------------------------------------------------- reconciliation


def test_every_number_matches_the_data(api, acme):
    mgmt = demo_user(acme, "management")
    got = api(mgmt).get("/api/v1/reports/overview/").data
    compare(got, expected(acme))
    assert got["applications"] > 20 and got["joinings"] >= 1  # the seed covers the pipeline


@pytest.mark.parametrize("which", ["job", "recruiter", "source", "client", "dates"])
def test_numbers_match_with_each_filter(api, acme, which):
    mgmt = demo_user(acme, "management")
    some = Application.objects.filter(company=acme, status="joined").select_related("job").first()
    params, kw = {}, {}
    if which == "job":
        params["job"] = kw["job"] = some.job_id
    elif which == "recruiter":
        params["recruiter"] = kw["recruiter"] = some.owner_id
    elif which == "source":
        params["source"] = kw["source"] = some.source_id
    elif which == "client":
        client = Job.objects.filter(company=acme, client__isnull=False).first().client_id
        params["client"] = kw["client"] = client
    else:
        d2 = timezone.localdate()
        d1 = d2 - timedelta(days=20)
        params.update(date_from=str(d1), date_to=str(d2))
        kw.update(d1=d1, d2=d2)
    got = api(mgmt).get("/api/v1/reports/overview/", params).data
    compare(got, expected(acme, **kw))


def test_sources_and_recruiters_match(api, acme):
    mgmt = demo_user(acme, "management")
    sources = api(mgmt).get("/api/v1/reports/sources/").data
    for row in sources:
        apps = Application.objects.filter(company=acme, source_id=row["source_id"])
        assert row["applications"] == apps.count()
        assert row["hires"] == apps.filter(status="joined").count()
        shortlisted = (
            StatusHistory.objects.filter(application__in=apps, to_status="shortlisted")
            .values("application_id")
            .distinct()
            .count()
        )
        assert row["shortlisted"] == shortlisted
    assert (
        sum(r["applications"] for r in sources)
        == Application.objects.filter(company=acme, source__isnull=False).count()
    )
    recs = api(mgmt).get("/api/v1/reports/recruiters/").data
    for row in recs:
        apps = Application.objects.filter(company=acme, owner_id=row["recruiter_id"])
        assert row["applications"] == apps.count()
        assert row["hires"] == apps.filter(status="joined").count()
        assert row["jobs_owned"] == Job.objects.filter(owner_id=row["recruiter_id"]).count()
    assert "email" not in str(recs) and "@" not in str(sources)


def test_today_counts(api, acme):
    """Fresh activity today shows up in the today numbers (IST)."""
    mgmt = demo_user(acme, "management")
    before = api(mgmt).get("/api/v1/reports/overview/").data
    app = Application.objects.filter(company=acme).first()
    old_applied = app.applied_at
    # The dashboard reads as crm_report through its own connection, which cannot see this
    # test's uncommitted writes: commit the change on a separate connection and undo it after.
    writer = _writer()
    sql = "UPDATE applications SET applied_at = %s WHERE id = %s"
    utc = ZoneInfo("UTC")
    with writer.cursor() as cur:
        cur.execute(sql, [timezone.now().astimezone(utc).replace(tzinfo=None), app.pk])
    try:
        after = api(mgmt).get("/api/v1/reports/overview/").data
        assert after["applications_today"] == before["applications_today"] + 1
        assert after["applications_week"] >= 1
    finally:
        with writer.cursor() as cur:
            cur.execute(sql, [old_applied.astimezone(utc).replace(tzinfo=None), app.pk])
        writer.close()


# ---------------------------------------------------------------- scope (rule 2) + isolation


def test_recruiter_sees_only_own_numbers(api, acme):
    rec = demo_user(acme, "recruiter1")
    got = api(rec).get("/api/v1/reports/overview/", {"recruiter": 999999}).data
    compare(got, expected(acme, recruiter=rec.pk))  # forced to their own, filter ignored
    names = {r["recruiter_id"] for r in api(rec).get("/api/v1/reports/recruiters/").data}
    assert names <= {rec.pk}


def test_client_sees_only_its_jobs(api, acme):
    from apps.hiring.models import ClientUser

    link = ClientUser.objects.filter(company=acme).select_related("user").first()
    got = api(link.user).get("/api/v1/reports/overview/").data
    compare(got, expected(acme, client=link.client_id))


def test_other_company_and_candidates(api, acme, make_user):
    globex = Company.objects.get(slug="globex-demo")
    g = User.objects.get(
        company=globex, email_hash=email_hash("management@globex-demo.example.test")
    )
    got = api(g).get("/api/v1/reports/overview/").data
    compare(got, expected(globex))
    assert got["applications"] != expected(acme)["applications"]
    cand = make_user(acme, None, user_type="candidate")
    assert api(cand).get("/api/v1/reports/overview/").status_code == 403


def test_dashboard_reads_as_crm_report_without_table_rights():
    """Rule 9: the dashboard connection is crm_report, which may read views only."""
    from django.db import DatabaseError

    with connections["reporting"].cursor() as cur:
        cur.execute("SELECT CURRENT_USER()")
        assert cur.fetchone()[0].startswith("crm_report@")
        cur.execute("SELECT COUNT(*) FROM vw_job_funnel")
        with pytest.raises(DatabaseError):
            cur.execute("SELECT COUNT(*) FROM candidates")


# ---------------------------------------------------------------- export


def test_excel_and_pdf_export(api, acme):
    mgmt = demo_user(acme, "management")
    xl = api(mgmt).get("/api/v1/reports/overview/export/", {"file": "xlsx"})
    assert xl.status_code == 200 and xl["Content-Type"].endswith("spreadsheetml.sheet")
    with zipfile.ZipFile(io.BytesIO(xl.content)) as z:
        names = z.namelist()
        assert "xl/workbook.xml" in names and "xl/worksheets/sheet4.xml" in names
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    total = expected(acme)["applications"]
    assert "Applications (period)" in sheet and f"<v>{total}</v>" in sheet
    pdf = api(mgmt).get("/api/v1/reports/overview/export/", {"file": "pdf"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert AuditLog.objects.filter(action="report.export").count() == 2
    rec = demo_user(acme, "recruiter1")
    assert api(rec).get("/api/v1/reports/overview/export/").status_code == 403  # no reports.export


# ---------------------------------------------------------------- forecast, risk, summary email


def test_forecast_and_drop_off_risk_are_explained(api, acme):
    mgmt = demo_user(acme, "management")
    fc = api(mgmt).get("/api/v1/reports/forecast/").data
    assert fc["basis"] and fc["based_on_hires"] == expected(acme)["joinings"]
    open_jobs = Job.objects.filter(company=acme, status="open").count()
    assert len(fc["jobs"]) == open_jobs
    risk = api(mgmt).get("/api/v1/reports/drop-off-risk/").data
    assert risk["rule"] and risk["high"] + risk["medium"] == len(risk["applications"])
    for item in risk["applications"]:
        assert item["days_in_status"] >= item["expected_days"] and item["why"]
        assert set(item) == {
            "application_id",
            "job_id",
            "status",
            "days_in_status",
            "expected_days",
            "risk",
            "why",
        }  # ids only, no names


def test_daily_summary_email_to_management(acme):
    from apps.analytics.services.daily import send_all

    result = send_all()
    assert result["acme-demo"] >= 1
    log = MessageLog.objects.filter(template__code="daily_summary").latest("id")
    assert "Open jobs:" in log.body and log.to_masked.startswith("m")


def test_contract_endpoints(api, acme):
    mgmt = demo_user(acme, "management")
    want = expected(acme)
    tth = api(mgmt).get("/api/v1/reports/time-to-hire/").data
    assert (
        tth["hires"] == want["joinings"] and tth["average"] == want["time_to_hire_days"]["average"]
    )
    cph = api(mgmt).get("/api/v1/reports/cost-per-hire/").data
    assert cph["cost_per_hire"] == want["cost_per_hire"]["cost_per_hire"] and cph["jobs"]
    integ = api(mgmt).get("/api/v1/reports/integrity/").data
    assert integ["pending"] == want["integrity_flags_pending"]
    funnel = api(mgmt).get("/api/v1/reports/funnel/").data
    assert funnel == want["funnel"]
    one = api(mgmt).get("/api/v1/reports/sources/export/", {"file": "xlsx"})
    with zipfile.ZipFile(io.BytesIO(one.content)) as z:
        assert [n for n in z.namelist() if "worksheets/" in n] == ["xl/worksheets/sheet1.xml"]
    assert api(mgmt).get("/api/v1/reports/nope/export/").status_code == 404
