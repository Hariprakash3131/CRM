"""Permissions come from role_permissions (rule 2): roles, scopes, cache invalidation."""

import pytest

from apps.platform.models import AuditLog, Permission, Role, RolePermission, Team, UserRole

pytestmark = pytest.mark.django_db


def test_seeded_matrix_matches_brief_4a(company_a, make_user, api):
    def me(role: str) -> dict:
        return api(make_user(company_a, role)).get("/api/v1/auth/me/").json()["permissions"]

    recruiter = me("Recruiter")
    assert recruiter["jobs.read"] == ["own"]
    assert recruiter["screening.override"] == ["own"]
    assert "jobs.approve" not in recruiter and "settings.read" not in recruiter

    interviewer = me("Interviewer")
    assert interviewer["interviews.read"] == ["assigned"]
    assert "offers.read" not in interviewer

    management = me("Management")
    assert management["reports.export"] == ["all"]
    assert not any(k.endswith((".create", ".update", ".delete")) for k in management)

    hr = me("HR Manager")
    assert hr["offers.approve"] == ["all"] and hr["settings.read"] == ["all"]
    assert "settings.update" not in hr

    admin = me("Admin")
    assert admin["settings.update"] == ["all"] and "screening.override" not in admin


def test_role_without_permission_gets_403_with_error_format(company_a, make_user, api):
    recruiter = make_user(company_a, "Recruiter")
    response = api(recruiter).get("/api/v1/users/")
    assert response.status_code == 403
    assert response.json() == {
        "code": "permission_denied",
        "message": "You do not have permission for this action.",
    }


def test_read_only_role_cannot_write(company_a, make_user, api):
    hr = make_user(company_a, "HR Manager")  # settings: read only
    assert api(hr).get("/api/v1/roles/").status_code == 200
    assert api(hr).post("/api/v1/teams/", {"name": "X"}, format="json").status_code == 403


def test_user_with_no_role_is_denied_everything(company_a, make_user, api):
    nobody = make_user(company_a, role=None)
    assert api(nobody).get("/api/v1/audit-logs/").status_code == 403
    assert api(nobody).get("/api/v1/auth/me/").json()["permissions"] == {}


@pytest.fixture
def audit_reader_role(company_a):
    """Custom role: audit.read with a scope set by each test."""
    role = Role.objects.create(company=company_a, name="Audit reader")
    perm = Permission.objects.get(company=company_a, module="audit", action="read")
    return role, perm


def _give(user, role):
    UserRole.objects.create(company=user.company, user=user, role=role)
    user.bump_perm_version()


@pytest.mark.parametrize(
    ("scope", "expected"),
    [("all", {"mine", "teammate", "other"}), ("team", {"mine", "teammate"}), ("own", {"mine"})],
)
def test_scopes_narrow_the_queryset(company_a, make_user, api, audit_reader_role, scope, expected):
    role, perm = audit_reader_role
    RolePermission.objects.create(company=company_a, role=role, permission=perm, scope=scope)
    team = Team.objects.create(company=company_a, name="Delivery")
    me = make_user(company_a, role=None, team=team)
    teammate = make_user(company_a, role=None, team=team)
    other = make_user(company_a, role=None)
    _give(me, role)
    for actor, label in ((me, "mine"), (teammate, "teammate"), (other, "other")):
        AuditLog.objects.create(company=company_a, actor=actor, action=f"test.{label}")

    rows = api(me).get("/api/v1/audit-logs/").json()["results"]
    seen = {r["action"].split(".")[1] for r in rows if r["action"].startswith("test.")}
    assert seen == expected


def test_assigned_scope_without_mapping_returns_nothing(
    company_a, make_user, api, audit_reader_role
):
    role, perm = audit_reader_role
    RolePermission.objects.create(company=company_a, role=role, permission=perm, scope="assigned")
    me = make_user(company_a, role=None)
    _give(me, role)
    AuditLog.objects.create(company=company_a, actor=me, action="test.mine")
    response = api(me).get("/api/v1/audit-logs/")
    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_role_change_takes_effect_on_the_same_token(company_a, make_user, api):
    admin = make_user(company_a, "Admin")
    recruiter = make_user(company_a, "Recruiter")
    client = api(recruiter)  # token issued before the change
    assert client.get("/api/v1/users/").status_code == 403  # also warms the permission cache

    admin_role = Role.objects.get(company=company_a, name="Admin")
    recruiter_role = Role.objects.get(company=company_a, name="Recruiter")
    response = api(admin).put(
        f"/api/v1/users/{recruiter.pk}/roles/",
        {"role_ids": [recruiter_role.pk, admin_role.pk]},
        format="json",
    )
    assert response.status_code == 200
    assert client.get("/api/v1/users/").status_code == 200

    api(admin).put(
        f"/api/v1/users/{recruiter.pk}/roles/", {"role_ids": [recruiter_role.pk]}, format="json"
    )
    assert client.get("/api/v1/users/").status_code == 403
    assert (
        AuditLog.objects.filter(action="user.roles_change", object_id=str(recruiter.pk)).count()
        == 2
    )


def test_role_permission_edit_takes_effect_for_its_users(company_a, make_user, api):
    admin = make_user(company_a, "Admin")
    manager = make_user(company_a, "Management")
    client = api(manager)
    assert client.get("/api/v1/audit-logs/").status_code == 403

    role = Role.objects.get(company=company_a, name="Management")
    current = api(admin).get(f"/api/v1/roles/{role.pk}/permissions/").json()["permissions"]
    audit_read = Permission.objects.get(company=company_a, module="audit", action="read")
    payload = [{"permission_id": p["permission_id"], "scope": p["scope"]} for p in current]
    payload.append({"permission_id": audit_read.pk, "scope": "all"})
    response = api(admin).put(
        f"/api/v1/roles/{role.pk}/permissions/", {"permissions": payload}, format="json"
    )
    assert response.status_code == 200, response.content

    assert client.get("/api/v1/audit-logs/").status_code == 200
    assert AuditLog.objects.filter(
        action="role.permissions_change", object_id=str(role.pk)
    ).exists()


def test_portal_role_cannot_be_given_to_staff(company_a, make_user, api):
    admin = make_user(company_a, "Admin")
    staff = make_user(company_a, "Recruiter")
    client_role = Role.objects.get(company=company_a, name="Client")
    response = api(admin).put(
        f"/api/v1/users/{staff.pk}/roles/", {"role_ids": [client_role.pk]}, format="json"
    )
    assert response.status_code == 400


def test_system_role_cannot_be_deleted(company_a, make_user, api):
    admin = make_user(company_a, "Admin")
    role = Role.objects.get(company=company_a, name="Recruiter")
    response = api(admin).delete(f"/api/v1/roles/{role.pk}/")
    assert response.status_code == 400
    assert Role.objects.filter(pk=role.pk).exists()
