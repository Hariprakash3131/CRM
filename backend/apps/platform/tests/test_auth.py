"""Staff login, refresh, logout, and staff/portal token separation."""

import pytest

from apps.platform.models import AuditLog, UserType
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"


def test_staff_login_returns_tokens_and_me(api, company_a, make_user):
    user = make_user(company_a, "Recruiter", email="ravi.recruiter@acme.example.test")
    response = api().post(
        LOGIN, {"email": "Ravi.Recruiter@acme.example.test", "password": PASSWORD}
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert {"access", "refresh", "user"} <= set(body)
    assert body["user"]["company"]["slug"] == "acme-staffing"
    assert body["user"]["roles"] == ["Recruiter"]
    assert AuditLog.objects.filter(action="auth.login", actor=user).exists()


@pytest.mark.parametrize("password", ["wrong-password", ""])
def test_wrong_password(api, company_a, make_user, password):
    make_user(company_a, email="a@acme.example.test")
    response = api().post(LOGIN, {"email": "a@acme.example.test", "password": password or "x"})
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"


def test_unknown_email_same_error(api, db):
    response = api().post(LOGIN, {"email": "nobody@example.test", "password": "x"})
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"


def test_inactive_user_cannot_login(api, company_a, make_user):
    make_user(company_a, email="gone@acme.example.test", is_active=False)
    response = api().post(LOGIN, {"email": "gone@acme.example.test", "password": PASSWORD})
    assert response.status_code == 401


def test_portal_users_cannot_use_password_login(api, company_a, make_user):
    make_user(company_a, "Candidate", user_type=UserType.CANDIDATE, email="cand@example.test")
    response = api().post(LOGIN, {"email": "cand@example.test", "password": PASSWORD})
    assert response.status_code == 401


def test_same_email_in_two_companies_needs_company(api, company_a, company_b, make_user):
    make_user(company_a, email="shared@example.test")
    make_user(company_b, email="shared@example.test")
    response = api().post(LOGIN, {"email": "shared@example.test", "password": PASSWORD})
    assert response.json()["code"] == "company_required"
    response = api().post(
        LOGIN, {"email": "shared@example.test", "password": PASSWORD, "company": "globex-hr"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["company"]["slug"] == "globex-hr"


def test_refresh_rotates_and_old_refresh_is_dead(api, company_a, make_user):
    make_user(company_a, email="r@acme.example.test")
    tokens = api().post(LOGIN, {"email": "r@acme.example.test", "password": PASSWORD}).json()
    first = api().post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]})
    assert first.status_code == 200
    assert first.json()["refresh"] != tokens["refresh"]
    again = api().post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]})
    assert again.status_code == 401
    assert again.json()["code"] == "token_invalid"


def test_refresh_fails_after_user_deactivated(api, company_a, make_user):
    user = make_user(company_a, email="d@acme.example.test")
    tokens = api().post(LOGIN, {"email": "d@acme.example.test", "password": PASSWORD}).json()
    user.is_active = False
    user.save()
    assert api().post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}).status_code == 401


def test_logout_blacklists_refresh(api, company_a, make_user):
    make_user(company_a, email="l@acme.example.test")
    tokens = api().post(LOGIN, {"email": "l@acme.example.test", "password": PASSWORD}).json()
    client = api()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert client.post("/api/v1/auth/logout/", {"refresh": tokens["refresh"]}).status_code == 204
    assert api().post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}).status_code == 401


def test_password_change(api, company_a, make_user):
    user = make_user(company_a, email="p@acme.example.test")
    client = api(user)
    bad = client.post(
        "/api/v1/auth/password/change/",
        {"old_password": "nope", "new_password": "An0ther-Fict!onal"},
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/v1/auth/password/change/",
        {"old_password": PASSWORD, "new_password": "An0ther-Fict!onal"},
    )
    assert ok.status_code == 204
    user.refresh_from_db()
    assert user.check_password("An0ther-Fict!onal")


# --------------------------------------------------------------- portal / staff separation


@pytest.mark.parametrize("portal_type,role", [("candidate", "Candidate"), ("client", "Client")])
@pytest.mark.parametrize("url", ["/api/v1/users/", "/api/v1/audit-logs/", "/api/v1/company/"])
def test_portal_tokens_cannot_open_staff_routes(api, company_a, make_user, portal_type, role, url):
    portal_user = make_user(company_a, role, user_type=portal_type)
    response = api(portal_user).get(url)
    assert response.status_code == 403
    assert response.json()["code"] == "wrong_portal"


def test_staff_token_cannot_use_candidate_portal(api, company_a, make_user):
    staff = make_user(company_a, "Super Admin")
    response = api(staff).get("/api/v1/portal/consents/")
    assert response.status_code == 403
    assert response.json()["code"] == "wrong_portal"


def test_client_token_cannot_use_candidate_portal(api, company_a, make_user):
    client_user = make_user(company_a, "Client", user_type=UserType.CLIENT)
    assert api(client_user).get("/api/v1/portal/consents/").status_code == 403


def test_candidate_can_use_own_portal_and_me(api, company_a, make_user):
    candidate = make_user(company_a, "Candidate", user_type=UserType.CANDIDATE)
    client = api(candidate)
    assert client.get("/api/v1/portal/consents/").status_code == 200
    me = client.get("/api/v1/auth/me/").json()
    assert me["user_type"] == "candidate"
    assert me["permissions"]["aptitude.take"] == ["own"]


def test_staff_role_on_portal_user_grants_nothing(api, company_a, make_user):
    """Even if a staff role were attached to a client user, it is ignored (role user_type)."""
    client_user = make_user(company_a, "Admin", user_type=UserType.CLIENT)
    assert api(client_user).get("/api/v1/auth/me/").json()["permissions"] == {}


def test_unauthenticated_gets_401_error_format(api, db):
    response = api().get("/api/v1/users/")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"
