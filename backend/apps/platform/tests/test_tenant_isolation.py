"""Two companies must never see each other's data (CLAUDE.md rule 1, acceptance test 10)."""

import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from apps.platform.models import AuditLog, Role, Team

pytestmark = pytest.mark.django_db


@pytest.fixture
def admins(company_a, company_b, make_user):
    return make_user(company_a, "Admin"), make_user(company_b, "Admin")


LIST_ENDPOINTS = [
    "/api/v1/users/",
    "/api/v1/roles/",
    "/api/v1/teams/",
    "/api/v1/permissions/",
    "/api/v1/message-templates/",
    "/api/v1/message-logs/",
    "/api/v1/audit-logs/",
    "/api/v1/integrations/",
]


@pytest.mark.parametrize("url", LIST_ENDPOINTS)
def test_lists_only_show_own_company(api, admins, url, company_a, company_b):
    admin_a, admin_b = admins
    Team.objects.create(company=company_a, name="A team")
    Team.objects.create(company=company_b, name="B team")
    AuditLog.objects.create(company=company_b, action="b.secret")

    response = api(admin_a).get(url)

    assert response.status_code == 200, response.content
    rows = response.json()
    rows = rows["results"] if isinstance(rows, dict) else rows
    body = str(rows)
    assert "B team" not in body and "b.secret" not in body
    assert str(admin_b.email) not in body


@pytest.mark.parametrize(
    "path",
    ["users/{user}/", "roles/{role}/", "roles/{role}/permissions/", "users/{user}/roles/"],
)
def test_other_company_objects_are_404(api, admins, company_b, path):
    admin_a, admin_b = admins
    role_b = Role.objects.get(company=company_b, name="Recruiter")
    url = "/api/v1/" + path.format(user=admin_b.pk, role=role_b.pk)
    assert api(admin_a).get(url).status_code == 404


def test_cannot_modify_other_company_role(api, admins, company_b):
    admin_a, _ = admins
    role_b = Role.objects.get(company=company_b, name="Recruiter")
    response = api(admin_a).put(
        f"/api/v1/roles/{role_b.pk}/permissions/", {"permissions": []}, format="json"
    )
    assert response.status_code == 404
    assert role_b.role_permissions.exists()


def test_cannot_attach_other_company_team_or_role(api, admins, company_b):
    admin_a, _ = admins
    team_b = Team.objects.create(company=company_b, name="B team")
    role_b = Role.objects.get(company=company_b, name="Recruiter")
    response = api(admin_a).post(
        "/api/v1/users/",
        {
            "full_name": "Fake Person",
            "email": "fake@a.example.test",
            "user_type": "staff",
            "team": team_b.pk,
            "role_ids": [role_b.pk],
        },
        format="json",
    )
    assert response.status_code == 400
    assert set(response.json()["fields"]) >= {"team"}


def test_create_always_uses_callers_company(api, admins, company_a):
    admin_a, _ = admins
    response = api(admin_a).post("/api/v1/teams/", {"name": "Sourcing"}, format="json")
    assert response.status_code == 201
    assert Team.objects.get(pk=response.json()["id"]).company_id == company_a.pk


def test_forged_company_claim_is_rejected(api, admins, company_b):
    admin_a, _ = admins
    token = RefreshToken.for_user(admin_a)
    token["company_id"] = company_b.pk
    token["user_type"] = "staff"
    client = api()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    response = client.get("/api/v1/users/")
    assert response.status_code == 401
    assert response.json()["code"] == "token_invalid"


def test_company_switch_header_denied_for_normal_admin(api, admins, company_b):
    admin_a, _ = admins
    response = api(admin_a).get("/api/v1/users/", HTTP_X_COMPANY_ID=str(company_b.pk))
    assert response.status_code == 403


def test_platform_admin_switch_is_audited_in_target_company(
    api, make_company, make_user, admins, company_b
):
    support = make_company("support", is_platform=True)
    support_user = make_user(support, "Super Admin", is_platform_admin=True)
    _, admin_b = admins

    response = api(support_user).get("/api/v1/users/", HTTP_X_COMPANY_ID=str(company_b.pk))

    assert response.status_code == 200
    assert admin_b.email in str(response.json())
    assert AuditLog.objects.filter(
        company=company_b, actor=support_user, action="platform.company_switch"
    ).exists()
