"""P12: privacy, security and cross-cutting acceptance tests 9, 10, 11 on the demo seed.

9  every AI score shows reason + evidence; every override has a reason and an audit row
10 two companies isolated; roles see only their data; candidates / clients cannot open staff APIs
11 recordings / clips deleted after retention (scores kept); candidate downloads / deletes data
plus: encryption at rest, rate limits + lockouts, security headers, webhooks, N+1, pagination.
"""

import io
import json
import os
import subprocess
import sys
import zipfile
from datetime import timedelta

import pytest
from django.db import connection
from django.test import override_settings
from django.urls import get_resolver
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from apps.ai_engine.models import AIResult
from apps.ai_engine.schemas import SCORING_FUNCTIONS
from apps.aptitude.models import PrecheckResult, TestAttempt, Violation
from apps.candidates.models import Candidate, CandidateFile, DataRequest, ScreeningResult
from apps.hiring.models import HireConfidenceReport
from apps.interviews.models import Interview, Recording, Scorecard
from apps.jobs.models import Application
from apps.platform.models import AuditLog, Company, MessageLog, User
from common.hashing import email_hash
from common.storage import file_exists, put_file
from seed.demo import DEMO_COMPANIES, purge_company, seed_demo

PASSWORD = "Demo-Fict!onal-2026"


@pytest.fixture(scope="module")
def seeded(django_db_setup, django_db_blocker, tmp_path_factory):
    root = tmp_path_factory.mktemp("blobs")
    with override_settings(LOCAL_BLOB_ROOT=str(root)), django_db_blocker.unblock():
        seed_demo(password=PASSWORD)
        yield root
        for company in Company.objects.filter(slug__in=[s for s, _ in DEMO_COMPANIES]):
            purge_company(company)


@pytest.fixture
def acme(seeded):
    with override_settings(LOCAL_BLOB_ROOT=str(seeded)):
        yield Company.objects.get(slug="acme-demo")


@pytest.fixture
def globex(seeded):
    return Company.objects.get(slug="globex-demo")


def demo(company, key):
    return User.objects.get(
        company=company, email_hash=email_hash(f"{key}@{company.slug}.example.test")
    )


# ================================================================== acceptance 9


@pytest.mark.django_db
def test_every_ai_score_has_reason_and_evidence(acme):
    scored = AIResult.objects.filter(function__in=SCORING_FUNCTIONS, status="ok")
    assert scored.exists()
    for r in scored:
        out = r.output or {}
        assert (r.reason or out.get("reason")) and (r.evidence or out.get("evidence")), r.pk
    for s in ScreeningResult.objects.all():
        assert s.reason.strip() and s.evidence, f"screening {s.pk}"
    for c in Scorecard.objects.all():
        assert c.summary.strip() and c.evidence, f"scorecard {c.pk}"
    for h in HireConfidenceReport.objects.all():
        assert h.summary.strip() and h.evidence, f"hire confidence {h.pk}"


@pytest.mark.django_db
def test_every_override_needs_a_reason_and_is_audited(api, acme):
    hr = api(demo(acme, "hr"))
    result = ScreeningResult.objects.filter(
        company=acme, application__status__in=["screened", "shortlisted", "not_qualified"]
    ).first()
    url = f"/api/v1/screening-results/{result.pk}/override/"
    other = "shortlisted" if result.final_decision != "shortlisted" else "not_qualified"
    assert hr.post(url, {"decision": other}, format="json").status_code == 400
    assert (
        hr.post(
            url, {"decision": other, "reason": "Portfolio reviewed by HR"}, format="json"
        ).status_code
        == 200
    )
    attempt = TestAttempt.objects.filter(
        company=acme, review_status="pending", status__in=["submitted", "frozen", "terminated"]
    ).first()
    url = f"/api/v1/attempts/{attempt.pk}/review/"
    assert hr.post(url, {"decision": "valid"}, format="json").status_code == 400
    assert (
        hr.post(
            url, {"decision": "valid", "reason": "Clip shows a notification only"}, format="json"
        ).status_code
        == 200
    )
    decisions = AuditLog.objects.filter(
        company=acme,
        action__in=[
            "screening.override",
            "proctoring.review",
            "round2.review",
            "cv_flag.review",
            "hr.selected",
            "hr.rejected",
            "hr.on_hold",
            "application.status_change",
            "interview.reschedule",
            "offer.withdrawn",
            "data.deletion_refused",
        ],
    )
    assert decisions.count() >= 2
    assert all(row.reason.strip() and row.actor_id for row in decisions)


# ================================================================== acceptance 10


def staff_list_urls():
    """Every router list endpoint (GET, no path args) of the staff API."""
    out = []
    for p in get_resolver().url_patterns:
        if str(p.pattern) != "api/v1/":
            continue
        stack = [("api/v1/", p)]
        while stack:
            prefix, node = stack.pop()
            for child in getattr(node, "url_patterns", []):
                route = prefix + str(child.pattern).replace("^", "").replace("$", "")
                if hasattr(child, "url_patterns"):
                    stack.append((route, child))
                    continue
                cls = getattr(child.callback, "cls", None)
                actions = getattr(child.callback, "actions", {}) or {}
                if cls and actions.get("get") == "list" and "<" not in route and "(?P" not in route:
                    if not route.startswith(("api/v1/portal/", "api/v1/client/", "api/v1/public/")):
                        out.append(("/" + route.replace("^", "").replace("$", ""), cls))
    return sorted(set(out), key=lambda x: x[0])


@pytest.mark.django_db
def test_candidates_and_clients_cannot_open_staff_apis(api, acme):
    from apps.hiring.models import ClientUser

    cand = Candidate.objects.filter(company=acme, user__isnull=False).first()
    client = ClientUser.objects.filter(company=acme).select_related("user").first().user
    allowed_for_clients = {"/api/v1/jobs/", "/api/v1/notifications/"}
    urls = staff_list_urls()
    assert len(urls) > 25
    for url, _cls in urls:
        if url == "/api/v1/notifications/":
            continue  # everyone's own bell
        r = api(cand.user).get(url)
        assert r.status_code in (403, 404), (url, r.status_code)
        if url not in allowed_for_clients:
            assert api(client).get(url).status_code in (403, 404), url


@pytest.mark.django_db
def test_companies_never_see_each_other(api, acme, globex):
    g_admin = demo(globex, "admin")
    checked = 0
    for url, cls in staff_list_urls():
        model = getattr(getattr(cls, "queryset", None), "model", None)
        if model is None or not hasattr(model, "company_id"):
            continue
        acme_ids = set(model.objects.filter(company=acme).values_list("id", flat=True)[:2000])
        if not acme_ids:
            continue
        r = api(g_admin).get(url, {"page_size": 100})
        if r.status_code == 403:
            continue  # admin role lacks this module: nothing leaks either
        assert r.status_code == 200, (url, r.status_code)
        ids = {row.get("id") for row in r.data["results"]}
        assert not (ids & acme_ids), url
        checked += 1
    assert checked >= 12


@pytest.mark.django_db
def test_recruiter_sees_only_own_candidates(api, acme):
    rec = demo(acme, "recruiter1")
    rows = api(rec).get("/api/v1/applications/", {"page_size": 100}).data["results"]
    assert rows and all(Application.objects.get(pk=r["id"]).owner_id == rec.pk for r in rows)


# ================================================================== acceptance 11: retention


@pytest.mark.django_db
def test_retention_deletes_recordings_and_clips_but_keeps_scores(acme):
    from apps.candidates.services.privacy import run_retention
    from apps.interviews.models import Interview as Itv

    itv = Itv.objects.filter(company=acme, scorecard__isnull=False).first()
    consent = __import__("apps.platform.models", fromlist=["Consent"]).Consent.objects.filter(
        company=acme
    ).first() or _consent(acme)
    old = Recording.objects.create(
        company=acme,
        interview=itv,
        consent=consent,
        duration_s=60,
        path=put_file(f"companies/{acme.pk}/interviews/{itv.pk}/old.webm", b"old"),
        delete_after=timezone.localdate() - timedelta(days=1),
    )
    fresh = Recording.objects.create(
        company=acme,
        interview=itv,
        consent=consent,
        duration_s=60,
        path=put_file(f"companies/{acme.pk}/interviews/{itv.pk}/new.webm", b"new"),
        delete_after=timezone.localdate() + timedelta(days=89),
    )
    attempt = TestAttempt.objects.filter(company=acme, percent__isnull=False).first()
    clip = Violation.objects.create(
        company=acme,
        attempt=attempt,
        kind="tab_switch",
        points=10,
        strike_no=1,
        occurred_at=timezone.now() - timedelta(days=95),
        clip_path=put_file(f"companies/{acme.pk}/attempts/{attempt.pk}/c.webm", b"clip"),
    )
    recent = Violation.objects.create(
        company=acme,
        attempt=attempt,
        kind="tab_switch",
        points=10,
        strike_no=1,
        occurred_at=timezone.now() - timedelta(days=5),
        clip_path=put_file(f"companies/{acme.pk}/attempts/{attempt.pk}/r.webm", b"clip"),
    )
    pre, _ = PrecheckResult.objects.get_or_create(
        attempt=attempt, defaults={"company": acme, "passed": True}
    )
    PrecheckResult.objects.filter(pk=pre.pk).update(
        id_photo_path=put_file(f"companies/{acme.pk}/attempts/{attempt.pk}/id.jpg", b"id"),
        created_at=timezone.now() - timedelta(days=100),
    )
    score_before, percent_before = itv.scorecard.total, attempt.percent

    old_path, fresh_path, clip_path = old.path, fresh.path, clip.clip_path
    counts = run_retention()["acme-demo"]
    assert counts["recordings"] >= 1 and counts["clips"] >= 1 and counts["id_photos"] >= 1
    old.refresh_from_db()
    fresh.refresh_from_db()
    clip.refresh_from_db()
    recent.refresh_from_db()
    assert old.deleted_at and not old.path and not file_exists(old_path)
    assert fresh.deleted_at is None and file_exists(fresh_path)
    assert clip.clip_deleted_at and not file_exists(clip_path)
    assert recent.clip_deleted_at is None and recent.clip_path
    assert PrecheckResult.objects.get(pk=pre.pk).id_photo_path == ""
    itv.scorecard.refresh_from_db()
    attempt.refresh_from_db()
    assert itv.scorecard.total == score_before and attempt.percent == percent_before
    assert AuditLog.objects.filter(action="recording.deleted", object_id=str(old.pk)).exists()
    assert AuditLog.objects.filter(action="clip.deleted", object_id=str(clip.pk)).exists()


def _consent(company):
    from apps.platform.models import Consent

    return Consent.objects.create(
        company=company, user=demo(company, "admin"), kind="recording", granted=True
    )


@pytest.mark.django_db
def test_retention_follows_the_company_setting(acme):
    from apps.candidates.services.privacy import run_retention
    from apps.platform.services.company_settings import update_settings

    attempt = TestAttempt.objects.filter(company=acme).first()
    v = Violation.objects.create(
        company=acme,
        attempt=attempt,
        kind="no_face",
        points=15,
        strike_no=1,
        occurred_at=timezone.now() - timedelta(days=40),
        clip_path="companies/x/clip.webm",
    )
    run_retention()
    assert Violation.objects.get(pk=v.pk).clip_deleted_at is None  # 40 < 90 days
    update_settings(acme, {"retention.recording_days": 30}, demo(acme, "admin"))
    run_retention()
    assert Violation.objects.get(pk=v.pk).clip_deleted_at is not None


# ================================================================== acceptance 11: data rights


@pytest.fixture
def candidate_user(acme):
    cand = (
        Candidate.objects.filter(company=acme, deleted_at__isnull=True)
        .exclude(applications__status="joined")
        .filter(files__isnull=False)
        .first()
    )
    if not cand.user_id:
        u = User.objects.create_user(
            company=acme, email=cand.email, user_type="candidate", full_name=cand.full_name
        )
        cand.user = u
        cand.save(update_fields=["user"])
    return cand


@pytest.mark.django_db
def test_candidate_downloads_their_data(
    api, acme, candidate_user, django_capture_on_commit_callbacks
):
    me = api(candidate_user.user)
    with django_capture_on_commit_callbacks(execute=True):
        r = me.post("/api/v1/portal/data-export/")
    assert r.status_code == 202
    req = DataRequest.objects.get(candidate=candidate_user, kind="export")
    assert req.status == "done"
    listed = me.get("/api/v1/portal/data-requests/").data
    assert set(listed) >= {"count", "results"} and listed["results"][0]["status"] == "done"
    url = me.get(f"/api/v1/portal/data-requests/{req.pk}/download/").data["url"]
    resp = api().get(url)
    data = b"".join(resp.streaming_content)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        mine = json.loads(z.read("my-data.json"))
        assert any(n.startswith("files/") for n in z.namelist())
    assert mine["profile"]["email"] == candidate_user.email
    assert mine["applications"] and "history" in mine["applications"][0]
    assert AuditLog.objects.filter(action="data.export_download", object_id=str(req.pk)).exists()
    assert MessageLog.objects.filter(template__code="data_export_ready").exists()
    other = Candidate.objects.filter(company=acme).exclude(pk=candidate_user.pk).first()
    other_req = DataRequest.objects.create(
        company=acme, candidate=other, kind="export", status="done", file_path="x.zip"
    )
    assert me.get(f"/api/v1/portal/data-requests/{other_req.pk}/download/").status_code == 404


@pytest.mark.django_db
def test_candidate_deletion_request_anonymises_after_hr_approval(api, acme, candidate_user):
    cand = candidate_user
    email, files = cand.email, [f.path for f in cand.files.all()]
    app_ids = list(cand.applications.values_list("id", flat=True))
    scores = list(
        ScreeningResult.objects.filter(application_id__in=app_ids).values_list("score", flat=True)
    )
    me = api(cand.user)
    r = me.post(
        "/api/v1/portal/data-deletion/", {"reason": "I no longer want to apply"}, format="json"
    )
    assert r.status_code == 201
    assert me.post("/api/v1/portal/data-deletion/", {}, format="json").status_code == 409
    req_id = r.data["id"]
    hr = api(demo(acme, "hr"))
    queue = hr.get("/api/v1/data-requests/").data["results"]
    assert req_id in [q["id"] for q in queue]
    rec = api(demo(acme, "recruiter1"))
    assert (
        rec.post(
            f"/api/v1/data-requests/{req_id}/decide/", {"approve": True}, format="json"
        ).status_code
        == 403
    )  # recruiters cannot delete candidates
    r = hr.post(f"/api/v1/data-requests/{req_id}/decide/", {"approve": True}, format="json")
    assert r.status_code == 200 and r.data["status"] == "done"

    cand.refresh_from_db()
    assert cand.deleted_at and cand.full_name.startswith("Deleted candidate")
    assert cand.email != email and cand.phone == "" and cand.date_of_birth is None
    assert not CandidateFile.objects.filter(candidate=cand).exists()
    assert not any(file_exists(p) for p in files)
    assert not cand.skills.exists() and not cand.experience.exists()
    assert sorted(
        ScreeningResult.objects.filter(application_id__in=app_ids).values_list("score", flat=True)
    ) == sorted(
        scores
    )  # scores kept
    user = User.objects.get(pk=cand.user_id)
    assert not user.is_active
    with connection.cursor() as cur:  # the old email is nowhere in clear or in the hashes
        cur.execute("SELECT COUNT(*) FROM candidates WHERE email_hash = %s", [email_hash(email)])
        assert cur.fetchone()[0] == 0
    assert not any(email in m.body for m in MessageLog.objects.filter(company=acme))
    assert AuditLog.objects.filter(action="candidate.deleted", object_id=str(cand.pk)).exists()


@pytest.mark.django_db
def test_deletion_refusal_needs_reason(api, acme):
    cand = Candidate.objects.filter(company=acme, deleted_at__isnull=True).last()
    req = DataRequest.objects.create(company=acme, candidate=cand, kind="delete")
    hr = api(demo(acme, "hr"))
    url = f"/api/v1/data-requests/{req.pk}/decide/"
    assert hr.post(url, {"approve": False}, format="json").status_code == 400
    r = hr.post(
        url, {"approve": False, "reason": "Joined employee: records kept by law"}, format="json"
    )
    assert r.data["status"] == "rejected"
    assert Candidate.objects.get(pk=cand.pk).deleted_at is None


# ================================================================== consent gating


@pytest.mark.django_db
def test_no_recording_without_consent(acme):
    """Recording uploads need the interview recording consent; aptitude needs proctoring +
    recording consent before start (each module has full API tests; this checks the gates)."""
    from apps.aptitude.services import engine
    from apps.interviews.services import ai_interview
    from apps.interviews.services.booking import ScheduleError

    itv = Interview.objects.filter(company=acme, round="round1").first()
    if not ai_interview.has_recording_consent(itv):
        with pytest.raises(ScheduleError) as err:
            ai_interview.recording_path(itv, "video/webm")
        assert err.value.code == "consent_required"
    attempt = TestAttempt.objects.filter(company=acme, status="not_started").first()
    if attempt:
        assert engine.has_consent(attempt) is False


# ================================================================== encryption at rest


@pytest.mark.django_db
def test_raw_database_has_no_plaintext_personal_data(acme):
    """Scan every text column of every table for the candidates' emails and phone numbers,
    and check the encrypted columns hold only ciphertext."""
    secrets = set()
    for c in Candidate.objects.filter(deleted_at__isnull=True):
        secrets.add(c.email)
        if c.phone:
            secrets.add(c.phone)
    for u in User.objects.all():
        secrets.add(u.email)
    secrets = {s for s in secrets if s and len(s) > 6}
    assert len(secrets) > 20
    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name FROM information_schema.columns WHERE "
            "table_schema = DATABASE() AND data_type IN ('varchar','text','longtext','json') "
            "AND table_name NOT LIKE 'vw_%%' AND table_name NOT LIKE 'django_%%' "
            "AND table_name NOT LIKE 'auth_%%' AND table_name NOT LIKE 'token_blacklist_%%'"
        )
        columns = cur.fetchall()
        leaks = []
        for table, column in columns:
            cur.execute(f"SELECT `{column}` FROM `{table}` WHERE `{column}` IS NOT NULL")
            for (value,) in cur.fetchall():
                text = str(value)
                if any(s in text for s in secrets):
                    leaks.append(f"{table}.{column}")
                    break
        assert not leaks, f"plaintext personal data in: {sorted(set(leaks))}"
        for table, cols in {
            "candidates": ["email", "phone", "current_ctc", "expected_ctc"],
            "users": ["email"],
            "offers": ["ctc", "breakup"],
            "message_logs": ["to_address", "body"],
        }.items():
            for col in cols:
                cur.execute(
                    f"SELECT `{col}` FROM `{table}` WHERE `{col}` IS NOT NULL AND "
                    f"`{col}` <> '' AND `{col}` NOT LIKE 'enc:%%'"
                )
                assert cur.fetchone() is None, f"{table}.{col} has a value that is not encrypted"


# ================================================================== rate limits + lockouts


@pytest.mark.django_db
def test_login_is_rate_limited_and_locked_after_wrong_passwords(api, acme, monkeypatch):
    from django.core.cache import cache

    cache.clear()
    url = "/api/v1/auth/login/"
    body = {"email": "admin@acme-demo.example.test", "company": "acme-demo"}
    for _ in range(10):
        r = api().post(url, {**body, "password": "wrong-password"}, format="json")
        assert r.status_code == 401
    r = api().post(url, {**body, "password": PASSWORD}, format="json")
    assert r.status_code == 429 and r.data["code"] == "login_locked"  # right password, locked
    assert AuditLog.objects.filter(action="auth.login_locked").exists()
    cache.clear()
    assert api().post(url, {**body, "password": PASSWORD}, format="json").status_code == 200

    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "3/min"})
    codes = [
        api().post(url, {**body, "password": "x"}, format="json").status_code for _ in range(4)
    ]
    assert codes[-1] == 429  # per-IP throttle on the auth endpoints
    cache.clear()


@pytest.mark.django_db
def test_otp_brute_force_is_locked(api, acme):
    from django.core.cache import cache

    cache.clear()
    cand = Candidate.objects.filter(company=acme, user__isnull=False).first()
    base = {"company": "acme-demo", "email": cand.email, "user_type": "candidate"}
    assert api().post("/api/v1/auth/otp/request/", base, format="json").status_code == 202
    codes = [
        api()
        .post("/api/v1/auth/otp/verify/", {**base, "code": "000001"}, format="json")
        .data["code"]
        for _ in range(6)
    ]
    assert codes[-1] == "otp_locked"


# ================================================================== headers + webhooks


@pytest.mark.django_db
def test_security_headers(api):
    r = api().get("/api/v1/health/")
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["X-Frame-Options"] == "DENY"
    assert r["Referrer-Policy"] == "same-origin"
    assert "default-src 'none'" in r["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in r["Content-Security-Policy"]
    assert r["Cache-Control"] == "no-store"
    assert "camera=()" in r["Permissions-Policy"]
    assert r["Cross-Origin-Opener-Policy"] == "same-origin"
    docs = api().get("/api/docs/")
    assert "Content-Security-Policy" not in docs  # Swagger UI needs its scripts


def test_production_settings_are_hardened():
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.staging",
        "DJANGO_SECRET_KEY": "x" * 50,
        "DJANGO_ALLOWED_HOSTS": "crm.example.test",
        "FIELD_ENCRYPTION_KEYS": "Zm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyMTI=",
        "FIELD_HASH_KEY": "h" * 32,
    }
    code = (
        "from django.conf import settings as s; import json; print(json.dumps(["
        "s.DEBUG, s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, "
        "s.SECURE_HSTS_SECONDS, s.SECURE_HSTS_INCLUDE_SUBDOMAINS, s.AI_FAKE_MODE]))"
    )
    out = subprocess.run(
        [sys.executable, "-c", f"import django; django.setup(); {code}"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    debug, ssl, sess, csrf, hsts, sub, fake = json.loads(out.stdout.strip().splitlines()[-1])
    assert not debug and ssl and sess and csrf and hsts >= 31536000 and sub and not fake


@pytest.mark.django_db
def test_marketplace_webhook_needs_the_secret(api, settings):
    settings.MARKETPLACE_WEBHOOK_SECRET = "fictional-shared-secret"
    url = "/api/v1/marketplace/webhook/"
    body = {"action": "Suspend", "subscriptionId": "none"}
    assert api().post(url, body, format="json").status_code == 401
    assert api().post(url, body, format="json", HTTP_X_MARKETPLACE_TOKEN="wrong").status_code == 401
    assert (
        api()
        .post(url, body, format="json", HTTP_X_MARKETPLACE_TOKEN="fictional-shared-secret")
        .status_code
        == 202
    )
    settings.MARKETPLACE_WEBHOOK_SECRET = ""
    assert (
        api().post(url, body, format="json", HTTP_X_MARKETPLACE_TOKEN="").status_code == 401
    )  # no secret, no entry


# ================================================================== N+1 + pagination


N_PLUS_ONE_URLS = [
    "/api/v1/jobs/",
    "/api/v1/applications/",
    "/api/v1/candidates/",
    "/api/v1/screening-results/",
    "/api/v1/cv-flags/",
    "/api/v1/attempts/",
    "/api/v1/interviews/",
    "/api/v1/round2/",
    "/api/v1/offers/",
    "/api/v1/hr-feedback/",
    "/api/v1/users/",
    "/api/v1/audit-logs/",
    "/api/v1/message-logs/",
    "/api/v1/talent-pool/",
    "/api/v1/joinings/",
    "/api/v1/data-requests/",
    "/api/v1/clients/",
    "/api/v1/chat/handovers/",
    "/api/v1/questions/",
    "/api/v1/notifications/",
]


@pytest.mark.django_db
@pytest.mark.parametrize("url", N_PLUS_ONE_URLS)
def test_list_queries_do_not_grow_with_rows(api, acme, url, django_assert_max_num_queries):
    """Same number of queries for 2 rows and for 20 rows: no query per row."""
    from django.db import connection as conn
    from django.test.utils import CaptureQueriesContext

    admin = demo(acme, "hr") if url != "/api/v1/users/" else demo(acme, "admin")
    client = api(admin)
    params = {"state": "active"} if "handovers" in url else {}
    with CaptureQueriesContext(conn) as small:
        r1 = client.get(url, {**params, "page_size": 2})
    with CaptureQueriesContext(conn) as big:
        r2 = client.get(url, {**params, "page_size": 20})
    assert r1.status_code == r2.status_code == 200, (url, r1.status_code)
    if len(r2.data["results"]) <= len(r1.data["results"]):
        pytest.skip(f"not enough rows on {url} to compare")
    assert len(big) <= len(small) + 1, (url, len(small), len(big))


def test_every_list_endpoint_is_paginated():
    for url, cls in staff_list_urls():
        assert getattr(cls, "pagination_class", None) is not None, url


@pytest.mark.parametrize(
    "url,header",
    [
        ("/api/v1/portal/attempts/1/", "x-test-token"),  # proctored test pages
        ("/api/v1/chat/sessions/1/messages/", "x-chat-token"),  # public chat widget
    ],
)
@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:5173"])
def test_cors_preflight_allows_the_token_headers(client, url, header):
    """Pages without a login send a token header from the browser; the preflight must allow it."""
    res = client.options(
        url,
        HTTP_ORIGIN="http://localhost:5173",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS=f"{header}, content-type",
    )
    allowed = res.headers.get("Access-Control-Allow-Headers", "")
    assert header in allowed
    assert "authorization" in allowed
