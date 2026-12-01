"""M7: acceptance 7 and 8 at API level, client sees only shared, HR decision guard, offer state
machine and expiry, OTP acceptance, next-best, onboarding, isolation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.candidates.services.status import StatusChangeError, change_status
from apps.hiring.models import Offer, OnboardingDocument
from apps.hiring.services import offers as offer_svc
from apps.platform.models import AuditLog, MessageLog, Notification

from .conftest import otp_from_email

pytestmark = pytest.mark.django_db
OFFER = {
    "designation": "Backend Engineer",
    "ctc": 1200000,
    "breakup": {"Basic": 600000, "HRA": 300000, "Special allowance": 300000},
    "joining_date": "2027-01-04",
    "location": "Chennai",
    "probation_months": 6,
    "terms": "Standard company policies apply.",
}


def hr_stage(api, staff, app, hr_slot, cap):
    """Recruiter creates the HR interview; it is booked; the application reaches HR."""
    r = api(staff["recruiter"]).post(
        "/api/v1/interviews/",
        {
            "application": app.pk,
            "round": "hr",
            "kind": "human",
            "interviewer": staff["hr"].pk,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    from apps.interviews.models import Interview
    from apps.interviews.services import booking

    with cap(execute=True):
        booking.book_slot(Interview.objects.get(pk=r.data["id"]), hr_slot.pk)
    app.refresh_from_db()
    assert app.status == "hr_interview"
    return r.data["id"]


def select(api, staff, app):
    r = api(staff["hr"]).post(
        "/api/v1/hr-feedback/",
        {
            "application": app.pk,
            "decision": "selected",
            "reason": "Strong system design answers and good culture fit.",
        },
        format="json",
    )
    assert r.status_code == 201, r.data


# ---------------------------------------------------------------- acceptance 7


def test_client_approves_hr_sees_history_and_confidence_then_selects(
    api, staff, client_user, finalists, hr_slot, django_capture_on_commit_callbacks
):
    client, cuser = client_user
    (app, _), (other, _) = finalists(2)
    rec, hr, me = api(staff["recruiter"]), api(staff["hr"]), api(cuser)

    r = rec.post(f"/api/v1/applications/{app.pk}/share/", {"note": "Top match"}, format="json")
    assert r.status_code == 201
    listed = me.get("/api/v1/client/candidates/").data["results"]
    assert [x["application"] for x in listed] == [app.pk]  # the other one is not shared
    row = listed[0]
    body = str(row)
    assert "finalist0@example.test" not in body and "98765" not in body  # no contact details
    assert row["rounds"]["round1_score"] == 90.0
    assert Notification.objects.filter(user=cuser, kind="candidate_shared").exists()

    r = me.post(
        f"/api/v1/client/candidates/{row['share_id']}/decision/",
        {"decision": "approved", "comment": "Please interview"},
        format="json",
    )
    assert r.status_code == 201
    app.refresh_from_db()
    assert app.status == "client_approved"

    itv_id = hr_stage(api, staff, app, hr_slot, django_capture_on_commit_callbacks)
    r = hr.post(
        f"/api/v1/interviews/{itv_id}/meeting-link/",
        {"url": "https://teams.microsoft.com/l/meetup-join/fictional"},
        format="json",
    )
    assert r.status_code == 200
    assert (
        hr.post(
            f"/api/v1/interviews/{itv_id}/meeting-link/",
            {"url": "https://evil.example.test/x"},
            format="json",
        ).status_code
        == 400
    )

    tl = hr.get(f"/api/v1/candidates/{app.candidate_id}/timeline/").data["results"]
    kinds = {e["kind"] for e in tl}
    assert {"shared_with_client", "interview_booked", "status_changed"} <= kinds  # history

    hc = hr.get(f"/api/v1/candidates/{app.candidate_id}/hire-confidence/", {"application": app.pk})
    assert hc.status_code == 200, hc.data
    assert hc.data["score"] > 0 and hc.data["recommendation"] and hc.data["evidence"]
    pdf = api().get(hc.data["pdf_url"])
    assert pdf.status_code == 200 and b"".join(pdf.streaming_content).startswith(b"%PDF")
    assert AuditLog.objects.filter(action="hire_confidence.view").exists()

    no_reason = hr.post(
        "/api/v1/hr-feedback/",
        {"application": app.pk, "decision": "selected", "reason": "ok"},
        format="json",
    )
    assert no_reason.status_code == 400 and no_reason.data["code"] == "reason_required"
    assert (
        api(staff["recruiter"])
        .post(
            "/api/v1/hr-feedback/",
            {"application": app.pk, "decision": "selected", "reason": "Recruiter is not HR " * 2},
            format="json",
        )
        .status_code
        == 403
    )
    select(api, staff, app)
    app.refresh_from_db()
    assert app.status == "selected"
    assert AuditLog.objects.filter(action="hr.selected", reason__contains="system design").exists()


def test_client_sees_only_shared_and_only_own_client(
    api, company_a, staff, client_user, finalists, make_user
):
    from apps.hiring.models import Client, ClientUser

    _, cuser = client_user
    ((app, _),) = finalists(1)
    other_client = Client.objects.create(company=company_a, name="Hooli Retail (fictional)")
    other_user = make_user(company_a, "Client", user_type="client")
    ClientUser.objects.create(company=company_a, client=other_client, user=other_user)
    assert api(cuser).get("/api/v1/client/candidates/").data["results"] == []
    api(staff["recruiter"]).post(f"/api/v1/applications/{app.pk}/share/", {}, format="json")
    assert len(api(cuser).get("/api/v1/client/candidates/").data["results"]) == 1
    assert api(other_user).get("/api/v1/client/candidates/").data["results"] == []
    share_id = api(cuser).get("/api/v1/client/candidates/").data["results"][0]["share_id"]
    r = api(other_user).post(
        f"/api/v1/client/candidates/{share_id}/decision/", {"decision": "approved"}, format="json"
    )
    assert r.status_code == 404
    assert api(cuser).get("/api/v1/candidates/").status_code == 403  # staff screen
    r = api(cuser).post(
        f"/api/v1/client/candidates/{share_id}/decision/", {"decision": "rejected"}, format="json"
    )
    assert r.status_code == 400 and r.data["code"] == "comment_required"


def test_job_request_becomes_draft_job(api, staff, client_user):
    _, cuser = client_user
    r = api(cuser).post(
        "/api/v1/client/job-requests/",
        {
            "title": "Data Analyst",
            "description": "SQL and dashboards",
            "skills": ["SQL", "Power BI"],
            "openings": 2,
            "budget_min": 500000,
            "budget_max": 800000,
        },
        format="json",
    )
    assert r.status_code == 201
    job = api(staff["recruiter"]).post(f"/api/v1/job-requests/{r.data['id']}/convert/")
    assert job.status_code == 201 and job.data["status"] == "draft"
    assert job.data["client"] == r.data["client"] and job.data["salary_max"] == 800000


# ---------------------------------------------------------------- HR decision guard


def test_hr_decision_needs_feedback_with_reason(
    api, staff, finalists, hr_slot, django_capture_on_commit_callbacks
):
    ((app, _),) = finalists(1)
    hr_stage(api, staff, app, hr_slot, django_capture_on_commit_callbacks)
    r = api(staff["hr"]).post(
        f"/api/v1/candidates/{app.candidate_id}/status/",
        {"application": app.pk, "status": "rejected", "reason": "Not a fit"},
        format="json",
    )
    assert r.status_code == 400 and "HR feedback" in r.data["message"]
    with pytest.raises(StatusChangeError):
        change_status(app, "selected", reason="sneaky")
    r = api(staff["hr"]).post(
        "/api/v1/hr-feedback/",
        {"application": app.pk, "decision": "on_hold", "reason": "Waiting for budget approval"},
        format="json",
    )
    assert r.status_code == 201
    app.refresh_from_db()
    assert app.status == "on_hold" and app.status_reason == "Waiting for budget approval"


def test_selected_impossible_outside_hr_stage(api, staff, finalists):
    ((app, _),) = finalists(1)  # round2_passed, not at HR yet
    r = api(staff["hr"]).post(
        "/api/v1/hr-feedback/",
        {"application": app.pk, "decision": "selected", "reason": "Skipping the HR interview"},
        format="json",
    )
    assert r.status_code == 409 and r.data["code"] == "not_at_hr_stage"


# ---------------------------------------------------------------- acceptance 8


@pytest.fixture
def selected(api, staff, finalists, hr_slot, django_capture_on_commit_callbacks):
    def _go(n=1):
        out = finalists(n)
        app, user = out[0]
        hr_stage(api, staff, app, hr_slot, django_capture_on_commit_callbacks)
        select(api, staff, app)
        return out

    return _go


def make_and_send(api, staff, app, cap):
    hr, rec = api(staff["hr"]), api(staff["recruiter"])
    r = hr.post("/api/v1/offers/", {"application": app.pk, **OFFER}, format="json")
    assert r.status_code == 201, r.data
    oid = r.data["id"]
    assert hr.post(f"/api/v1/offers/{oid}/send/").data["code"] == "invalid_transition"
    assert hr.post(f"/api/v1/offers/{oid}/submit/").data["status"] == "pending_approval"
    assert hr.patch(f"/api/v1/offers/{oid}/", {"ctc": 1}, format="json").status_code == 409
    assert rec.post(f"/api/v1/offers/{oid}/approve/").status_code == 403  # not HR Manager
    assert hr.post(f"/api/v1/offers/{oid}/approve/").data["status"] == "approved"
    with cap(execute=True):
        r = hr.post(f"/api/v1/offers/{oid}/send/")
    assert r.data["status"] == "sent"
    return oid


def test_offer_approved_sent_otp_accepted_documents_verified_joined(
    api, staff, selected, django_capture_on_commit_callbacks
):
    """Acceptance 8."""
    ((app, cuser),) = selected(1)
    cap = django_capture_on_commit_callbacks
    oid = make_and_send(api, staff, app, cap)
    offer = Offer.objects.get(pk=oid)
    assert (offer.valid_until - offer.sent_at).days == 7
    assert offer.pdf_path and MessageLog.objects.filter(template__code="offer_sent").exists()
    app.refresh_from_db()
    assert app.status == "offer_sent"

    me = api(cuser)
    mine = me.get(f"/api/v1/portal/offers/{oid}/").data
    assert mine["ctc"] == 1200000 and mine["pdf_url"]
    assert mine["breakup"] == OFFER["breakup"]  # an object, not the decrypted JSON text
    assert me.post(f"/api/v1/portal/offers/{oid}/code/").status_code == 202
    code = otp_from_email(cuser.email)
    wrong = "000000" if code != "000000" else "111111"
    r = me.post(f"/api/v1/portal/offers/{oid}/accept/", {"code": wrong}, format="json")
    assert r.status_code == 400 and r.data["code"] == "otp_invalid"
    r = me.post(
        f"/api/v1/portal/offers/{oid}/accept/",
        {"code": code},
        format="json",
        REMOTE_ADDR="203.0.113.7",
    )
    assert r.status_code == 200 and r.data["status"] == "accepted"
    offer.refresh_from_db()
    assert offer.accepted_at and offer.accepted_ip == "203.0.113.7"  # time + IP saved
    app.refresh_from_db()
    assert app.status == "offer_accepted"

    docs = me.get("/api/v1/portal/onboarding/documents/").data
    assert len(docs) == 8 and {d["status"] for d in docs} == {"pending"}

    def upload(doc_id):
        up = me.post(
            f"/api/v1/portal/onboarding/documents/{doc_id}/upload-url/",
            {"content_type": "application/pdf"},
            format="json",
        ).data
        assert (
            me.generic(
                "PUT", up["url"], b"%PDF fictional", content_type="application/pdf"
            ).status_code
            == 201
        )
        r = me.post(
            "/api/v1/portal/onboarding/documents/",
            {"document": doc_id, "path": up["path"], "original_name": "doc.pdf"},
            format="json",
        )
        assert r.data["status"] == "uploaded"

    for d in docs:
        upload(d["id"])
    hr = api(staff["hr"])
    first = docs[0]["id"]
    r = hr.post(
        f"/api/v1/onboarding/documents/{first}/verify/", {"decision": "rejected"}, format="json"
    )
    assert r.status_code == 400  # reason required
    r = hr.post(
        f"/api/v1/onboarding/documents/{first}/verify/",
        {"decision": "rejected", "reason": "Photo is blurred"},
        format="json",
    )
    assert r.data["status"] == "rejected"
    assert MessageLog.objects.filter(template__code="document_rejected").exists()
    joining = app.joining
    r = hr.post(f"/api/v1/joinings/{joining.pk}/", {"status": "joined"}, format="json")
    assert r.status_code == 409 and r.data["code"] == "documents_pending"

    upload(first)  # re-upload after rejection
    for d in docs:
        r = hr.post(
            f"/api/v1/onboarding/documents/{d['id']}/verify/",
            {"decision": "verified"},
            format="json",
        )
        assert r.data["status"] == "verified"
    assert hr.get(f"/api/v1/onboarding/documents/{first}/file/").status_code == 200
    assert AuditLog.objects.filter(action="document.view").exists()
    r = hr.post(f"/api/v1/joinings/{joining.pk}/", {"status": "confirmed"}, format="json")
    assert r.data["status"] == "confirmed"  # joining date confirmed
    r = hr.post(f"/api/v1/joinings/{joining.pk}/", {"status": "joined"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "joined"
    app.refresh_from_db()
    assert app.status == "joined"


# ---------------------------------------------------------------- offer rules


def test_offer_only_for_selected_and_one_at_a_time(api, staff, finalists, selected):
    ((not_selected, _),) = finalists(1, start=5)
    hr = api(staff["hr"])
    r = hr.post("/api/v1/offers/", {"application": not_selected.pk, **OFFER}, format="json")
    assert r.status_code == 409 and r.data["code"] == "not_selected"
    ((app, _),) = selected(1)
    assert (
        hr.post("/api/v1/offers/", {"application": app.pk, **OFFER}, format="json").status_code
        == 201
    )
    r = hr.post("/api/v1/offers/", {"application": app.pk, **OFFER}, format="json")
    assert r.data["code"] == "offer_exists"
    bad = {**OFFER, "breakup": {"Basic": 1}}
    assert (
        hr.post("/api/v1/offers/", {"application": app.pk, **bad}, format="json").status_code == 400
    )


def test_day5_reminder_and_day7_expiry(api, staff, selected, django_capture_on_commit_callbacks):
    (app, cuser), (other, _) = selected(2)
    oid = make_and_send(api, staff, app, django_capture_on_commit_callbacks)
    now = timezone.now()
    Offer.objects.filter(pk=oid).update(
        sent_at=now - timedelta(days=4, minutes=1), valid_until=now + timedelta(days=3)
    )
    assert offer_svc.run_offer_clock() == {"reminded": 1, "expired": 0}
    assert offer_svc.run_offer_clock() == {"reminded": 0, "expired": 0}  # once
    assert MessageLog.objects.filter(template__code="offer_reminder").count() == 1
    Offer.objects.filter(pk=oid).update(valid_until=now - timedelta(minutes=1))
    assert offer_svc.run_offer_clock()["expired"] == 1
    assert Offer.objects.get(pk=oid).status == "expired"
    app.refresh_from_db()
    assert app.status == "on_hold"
    note = Notification.objects.filter(kind="next_best").first()
    assert note and other.candidate.full_name in note.title
    r = api(cuser).post(f"/api/v1/portal/offers/{oid}/code/")
    assert r.status_code == 409


def test_accept_after_validity_is_refused_and_expires(
    api, staff, selected, django_capture_on_commit_callbacks
):
    ((app, cuser),) = selected(1)
    oid = make_and_send(api, staff, app, django_capture_on_commit_callbacks)
    me = api(cuser)
    me.post(f"/api/v1/portal/offers/{oid}/code/")
    code = otp_from_email(cuser.email)
    Offer.objects.filter(pk=oid).update(valid_until=timezone.now() - timedelta(seconds=1))
    r = me.post(f"/api/v1/portal/offers/{oid}/accept/", {"code": code}, format="json")
    assert r.status_code == 409 and r.data["code"] == "offer_expired"
    assert Offer.objects.get(pk=oid).status == "expired"  # kept although the call failed


def test_decline_needs_reason_and_suggests_next_best(
    api, staff, selected, django_capture_on_commit_callbacks
):
    (app, cuser), (second, _), (third, _) = selected(3)
    oid = make_and_send(api, staff, app, django_capture_on_commit_callbacks)
    me = api(cuser)
    assert (
        me.post(f"/api/v1/portal/offers/{oid}/decline/", {"reason": ""}, format="json").status_code
        == 400
    )
    r = me.post(
        f"/api/v1/portal/offers/{oid}/decline/", {"reason": "Accepted another offer"}, format="json"
    )
    assert r.status_code == 200 and r.data["status"] == "declined"
    app.refresh_from_db()
    assert app.status == "offer_declined" and app.status_reason == "Accepted another offer"
    best = api(staff["hr"]).get(f"/api/v1/offers/{oid}/next-best/").data
    assert [b["application"] for b in best] == [second.pk, third.pk]  # Round 1: 80 > 70
    assert best[0]["score"] > best[1]["score"]


def test_not_joined_needs_reason_and_suggests_next(
    api, staff, selected, django_capture_on_commit_callbacks
):
    (app, cuser), (second, _) = selected(2)
    oid = make_and_send(api, staff, app, django_capture_on_commit_callbacks)
    me = api(cuser)
    me.post(f"/api/v1/portal/offers/{oid}/code/")
    me.post(
        f"/api/v1/portal/offers/{oid}/accept/", {"code": otp_from_email(cuser.email)}, format="json"
    )
    jid = app.joining.pk
    hr = api(staff["hr"])
    assert (
        hr.post(f"/api/v1/joinings/{jid}/", {"status": "not_joined"}, format="json").status_code
        == 400
    )
    r = hr.post(
        f"/api/v1/joinings/{jid}/", {"status": "not_joined", "reason": "Relocated"}, format="json"
    )
    assert r.data["status"] == "not_joined"
    app.refresh_from_db()
    assert app.status == "withdrawn"
    assert Notification.objects.filter(
        kind="next_best", title__contains=second.candidate.full_name
    ).exists()


# ---------------------------------------------------------------- isolation


def test_isolation(api, company_b, make_user, staff, selected, django_capture_on_commit_callbacks):
    ((app, cuser),) = selected(1)
    oid = make_and_send(api, staff, app, django_capture_on_commit_callbacks)
    b = api(make_user(company_b, "HR Manager"))
    assert b.get("/api/v1/offers/").data["results"] == []
    assert b.get(f"/api/v1/offers/{oid}/").status_code == 404
    assert b.get("/api/v1/clients/").data["results"] == []
    assert b.get(f"/api/v1/onboarding/{app.pk}/documents/").status_code == 404
    stranger = make_user(app.company, None, user_type="candidate", email="stranger@example.test")
    assert api(stranger).get(f"/api/v1/portal/offers/{oid}/").status_code == 404
    assert (
        api(stranger)
        .post(f"/api/v1/portal/offers/{oid}/accept/", {"code": "123456"}, format="json")
        .status_code
        == 404
    )
    assert not OnboardingDocument.objects.filter(application__candidate__user=stranger).exists()


def test_client_job_list_counts_applications(api, client_user, agency_job, finalists):
    """The client dashboard shows how many people applied to each of its jobs."""
    _, cuser = client_user
    finalists(2)
    rows = api(cuser).get("/api/v1/client/jobs/").data["results"]
    row = next(r for r in rows if r["id"] == agency_job.pk)
    assert row["application_count"] == 2
