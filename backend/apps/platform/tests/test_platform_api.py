"""Seeds, settings, users, templates, messaging, notifications, consents, encryption."""

import pytest
from django.db import connection

from apps.platform.messaging import send_email
from apps.platform.messaging.providers import ConsoleProvider
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.models import (
    AuditLog,
    Consent,
    MessageLog,
    Notification,
    Permission,
    Role,
    User,
    UserType,
)
from apps.platform.seed_data import CATALOGUE
from apps.platform.services.notifications import notify
from apps.platform.services.seed import seed_company

pytestmark = pytest.mark.django_db


def test_seed_is_complete_and_idempotent(company_a):
    roles = set(Role.objects.filter(company=company_a).values_list("name", flat=True))
    assert roles == {
        "Super Admin",
        "Admin",
        "HR Manager",
        "Recruiter",
        "Interviewer",
        "Management",
        "Client",
        "Candidate",
    }
    assert Permission.objects.filter(company=company_a).count() == sum(map(len, CATALOGUE.values()))
    assert seed_company(company_a)["roles_created"] == 0
    assert Role.objects.get(company=company_a, name="Client").user_type == "client"


def test_settings_defaults_update_and_validation(api, company_a, make_user):
    admin = make_user(company_a, "Admin")
    client = api(admin)
    current = client.get("/api/v1/company/settings/").json()["settings"]
    assert current["screening.cutoffs"] == {"shortlist": 60, "review": 40}
    assert current["retention.recording_days"] == 90

    bad = client.put(
        "/api/v1/company/settings/",
        {
            "settings": {
                "screening.weights": {
                    "skills": 90,
                    "experience": 25,
                    "projects": 15,
                    "qualification": 10,
                    "other": 10,
                }
            }
        },
        format="json",
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "validation_error"

    unknown = client.put("/api/v1/company/settings/", {"settings": {"nope": 1}}, format="json")
    assert unknown.status_code == 400

    ok = client.put(
        "/api/v1/company/settings/", {"settings": {"retention.recording_days": 60}}, format="json"
    )
    assert ok.json()["settings"]["retention.recording_days"] == 60
    assert AuditLog.objects.filter(company=company_a, action="settings.update").exists()


def test_create_user_with_roles_and_encryption(api, company_a, make_user):
    admin = make_user(company_a, "Admin")
    recruiter_role = Role.objects.get(company=company_a, name="Recruiter")
    response = api(admin).post(
        "/api/v1/users/",
        {
            "full_name": "Kavya Recruiter (fictional)",
            "email": "Kavya@Acme.example.test",
            "phone": "98765 43210",
            "user_type": "staff",
            "role_ids": [recruiter_role.pk],
            "password": "Fict!onal-Pass-2026",
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["email"] == "kavya@acme.example.test"
    assert body["phone"] == "+919876543210"
    assert body["roles"] == ["Recruiter"]
    assert "password" not in body

    with connection.cursor() as cursor:
        cursor.execute("SELECT email, phone FROM users WHERE id = %s", [body["id"]])
        raw_email, raw_phone = cursor.fetchone()
    assert raw_email.startswith("enc:") and "kavya" not in raw_email
    assert raw_phone.startswith("enc:") and "9876543210" not in raw_phone

    dup = api(admin).post(
        "/api/v1/users/",
        {"full_name": "Dup", "email": "kavya@acme.example.test", "user_type": "staff"},
        format="json",
    )
    assert dup.status_code == 400 and "email" in dup.json()["fields"]


def test_encrypted_field_cannot_be_filtered():
    with pytest.raises(TypeError):
        list(User.objects.filter(email="someone@example.test"))


def test_deactivate_user_and_no_delete(api, company_a, make_user):
    admin = make_user(company_a, "Admin")
    target = make_user(company_a, "Recruiter")
    client = api(admin)
    assert client.delete(f"/api/v1/users/{target.pk}/").status_code == 405
    assert client.post(f"/api/v1/users/{target.pk}/deactivate/").json()["is_active"] is False
    assert client.post(f"/api/v1/users/{admin.pk}/deactivate/").status_code == 400
    assert api(target).get("/api/v1/auth/me/").status_code == 401


def test_template_preview_and_bad_syntax(api, company_a, make_user):
    admin = make_user(company_a, "Admin")
    client = api(admin)
    created = client.post(
        "/api/v1/message-templates/",
        {
            "code": "shortlisted",
            "channel": "email",
            "language": "en",
            "subject": "Good news, {{ name }}",
            "body": "Hi {{ name }}, you are shortlisted for {{ job }}.",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    preview = client.post(
        f"/api/v1/message-templates/{created.json()['id']}/preview/",
        {"context": {"name": "Asha", "job": "Python Developer"}},
        format="json",
    )
    assert preview.json()["subject"] == "Good news, Asha"
    bad = client.post(
        "/api/v1/message-templates/",
        {"code": "broken", "channel": "email", "body": "{% if %}"},
        format="json",
    )
    assert bad.status_code == 400


def test_messaging_service_logs_and_delivers(company_a, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        log = send_email(
            company_a,
            to="Lead@Example.test",
            template_code="welcome_staff",
            context={"name": "Lead", "login_url": "https://crm.example.test"},
        )
    log.refresh_from_db()
    assert log.status == "sent" and log.provider == "console"
    assert log.to_masked == "l***@example.test"
    assert ConsoleProvider.outbox[-1].subject == "Welcome to Acme Staffing (fictional) CRM"


def test_messaging_permanent_failure_marked_failed(
    company_a, monkeypatch, django_capture_on_commit_callbacks
):
    def boom(self, message):
        raise ValueError("HTTP 400: invalid number")

    monkeypatch.setattr(ConsoleProvider, "send", boom)
    with django_capture_on_commit_callbacks(execute=True):
        log = send_email(company_a, to="x@example.test", template_code="welcome_staff")
    log.refresh_from_db()
    assert log.status == "failed" and "invalid number" in log.error


def test_missing_template_raises(company_a):
    with pytest.raises(TemplateNotFound):
        send_email(company_a, to="x@example.test", template_code="does_not_exist")


def test_messages_send_endpoint(api, company_a, make_user, django_capture_on_commit_callbacks):
    admin = make_user(company_a, "Admin")
    target = make_user(company_a, "Recruiter", email="target@acme.example.test")
    with django_capture_on_commit_callbacks(execute=True):
        response = api(admin).post(
            "/api/v1/messages/send/",
            {
                "user_id": target.pk,
                "channel": "email",
                "template_code": "welcome_staff",
                "context": {"login_url": "https://crm.example.test"},
            },
            format="json",
        )
    assert response.status_code == 202
    assert MessageLog.objects.get(pk=response.json()["message_log_id"]).status == "sent"
    logs = api(admin).get("/api/v1/message-logs/").json()["results"]
    assert logs[0]["to_masked"] == "t***@acme.example.test" and "body" not in logs[0]


def test_notifications_are_private(api, company_a, make_user):
    alice, bob = make_user(company_a, "Recruiter"), make_user(company_a, "Recruiter")
    note = notify(alice, kind="test", title="For Alice")
    assert api(bob).get("/api/v1/notifications/").json()["count"] == 0
    assert api(bob).post(f"/api/v1/notifications/{note.pk}/read/").status_code == 404
    assert api(alice).post(f"/api/v1/notifications/{note.pk}/read/").json()["is_read"] is True
    notify(alice, kind="test", title="Second")
    assert api(alice).post("/api/v1/notifications/read-all/").json() == {"updated": 1}
    assert Notification.objects.filter(user=alice, is_read=False).count() == 0


def test_candidate_records_consent_and_staff_can_read(api, company_a, make_user):
    candidate = make_user(company_a, "Candidate", user_type=UserType.CANDIDATE)
    response = api(candidate).post(
        "/api/v1/portal/consents/",
        {"kind": "recording", "version": "1.0", "granted": True},
        format="json",
    )
    assert response.status_code == 201
    consent = Consent.objects.get()
    assert consent.user == candidate and consent.ip == "127.0.0.1"
    hr = make_user(company_a, "HR Manager")
    assert api(hr).get("/api/v1/consents/").json()["count"] == 1
    assert AuditLog.objects.filter(action="consent.granted").exists()


def test_integration_secrets_are_write_only(api, company_a, make_user):
    admin = make_user(company_a, "Admin")
    client = api(admin)
    created = client.post(
        "/api/v1/integrations/",
        {"kind": "msg91", "config": {"auth_key": "fake-key"}},
        format="json",
    )
    assert created.status_code == 201
    assert "config" not in created.json() and created.json()["configured_keys"] == ["auth_key"]
    result = client.post(f"/api/v1/integrations/{created.json()['id']}/test/").json()
    assert result["status"] == "incomplete" and "sender_id" in result["message"]
    audit = AuditLog.objects.get(action="integration.create")
    assert "fake-key" not in str(audit.changes)


def test_audit_log_is_append_only(company_a):
    row = AuditLog.objects.create(company=company_a, action="x")
    with pytest.raises(RuntimeError):
        row.save()
    with pytest.raises(RuntimeError):
        row.delete()


def test_not_found_error_format(api, company_a, make_user):
    response = api(make_user(company_a, "Admin")).get("/api/v1/users/999999/")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_swagger_lists_every_m1_endpoint(api, db):
    paths = (
        api().get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json").json()["paths"]
    )
    expected = [
        "/api/v1/auth/login/",
        "/api/v1/auth/refresh/",
        "/api/v1/auth/logout/",
        "/api/v1/auth/me/",
        "/api/v1/auth/otp/request/",
        "/api/v1/auth/otp/verify/",
        "/api/v1/auth/password/change/",
        "/api/v1/company/",
        "/api/v1/company/settings/",
        "/api/v1/subscription/",
        "/api/v1/marketplace/webhook/",
        "/api/v1/users/",
        "/api/v1/users/{id}/roles/",
        "/api/v1/users/{id}/deactivate/",
        "/api/v1/teams/",
        "/api/v1/roles/",
        "/api/v1/roles/{id}/permissions/",
        "/api/v1/permissions/",
        "/api/v1/message-templates/",
        "/api/v1/message-templates/{id}/preview/",
        "/api/v1/message-logs/",
        "/api/v1/messages/send/",
        "/api/v1/notifications/",
        "/api/v1/notifications/{id}/read/",
        "/api/v1/notifications/read-all/",
        "/api/v1/audit-logs/",
        "/api/v1/consents/",
        "/api/v1/portal/consents/",
        "/api/v1/integrations/",
        "/api/v1/integrations/{id}/test/",
    ]
    missing = [p for p in expected if p not in paths]
    assert missing == []
