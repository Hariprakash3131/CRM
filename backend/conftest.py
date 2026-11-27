"""Shared pytest fixtures. All data is fictional (CLAUDE.md rule 10)."""

from __future__ import annotations

import itertools

import pytest
from rest_framework.test import APIClient

from apps.platform.messaging.providers import ConsoleProvider
from apps.platform.models import Company, Role, User, UserRole, UserType
from apps.platform.services.auth import issue_tokens
from apps.platform.services.seed import seed_company

PASSWORD = "Fict!onal-Pass-2026"
_seq = itertools.count(1)


@pytest.fixture(autouse=True)
def _clean_outbox():
    ConsoleProvider.outbox.clear()
    yield
    ConsoleProvider.outbox.clear()


@pytest.fixture
def make_company(db):
    def _make(slug: str | None = None, **kw) -> Company:
        slug = slug or f"co-{next(_seq)}"
        company = Company.objects.create(name=kw.pop("name", slug.title()), slug=slug, **kw)
        seed_company(company)
        return company

    return _make


@pytest.fixture
def company_a(make_company) -> Company:
    return make_company("acme-staffing", name="Acme Staffing (fictional)")


@pytest.fixture
def company_b(make_company) -> Company:
    return make_company("globex-hr", name="Globex HR (fictional)")


@pytest.fixture
def make_user(db):
    def _make(
        company: Company,
        role: str | None = "Admin",
        *,
        user_type: str = UserType.STAFF,
        email: str | None = None,
        **extra,
    ) -> User:
        n = next(_seq)
        user = User.objects.create_user(
            company=company,
            email=email or f"user{n}@{company.slug}.example.test",
            full_name=extra.pop("full_name", f"Test User {n}"),
            user_type=user_type,
            password=PASSWORD,
            **extra,
        )
        if role:
            UserRole.objects.create(
                company=company, user=user, role=Role.objects.get(company=company, name=role)
            )
        return user

    return _make


@pytest.fixture
def api():
    """api(user) -> APIClient authenticated as that user; api() -> anonymous client."""

    def _client(user: User | None = None, **headers) -> APIClient:
        client = APIClient(**headers)
        if user is not None:
            client.credentials(
                HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}", **headers
            )
        return client

    return _client
