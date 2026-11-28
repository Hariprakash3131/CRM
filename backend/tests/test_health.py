import pytest

from common import views


@pytest.fixture
def all_up(monkeypatch):
    monkeypatch.setattr(views, "check_database", lambda: True)
    monkeypatch.setattr(views, "check_cache", lambda: True)


def test_health_ok_without_auth(client, all_up):
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": True, "cache": True}}


def test_health_without_trailing_slash_redirects(client, all_up):
    response = client.get("/api/v1/health")
    assert response.status_code == 301
    assert response["Location"] == "/api/v1/health/"


def test_health_reports_503_when_database_down(client, monkeypatch):
    monkeypatch.setattr(views, "check_database", lambda: False)
    monkeypatch.setattr(views, "check_cache", lambda: True)
    response = client.get("/api/v1/health/")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["database"] is False


@pytest.mark.django_db
def test_database_check_really_queries_mysql():
    """Runs against the real MySQL test DB (CI service / docker compose)."""
    assert views.check_database() is True
