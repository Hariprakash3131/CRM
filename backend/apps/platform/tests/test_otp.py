"""Portal email OTP: delivery, single use, expiry, attempt lock, rate limit, no enumeration."""

import re
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.platform.messaging.providers import ConsoleProvider
from apps.platform.models import OtpCode, UserType

pytestmark = pytest.mark.django_db

REQ = "/api/v1/auth/otp/request/"
VERIFY = "/api/v1/auth/otp/verify/"


@pytest.fixture
def candidate(company_a, make_user):
    return make_user(
        company_a,
        "Candidate",
        user_type=UserType.CANDIDATE,
        email="priya.c@example.test",
        full_name="Priya Candidate (fictional)",
    )


def payload(**kw):
    return {
        "company": "acme-staffing",
        "email": "priya.c@example.test",
        "user_type": "candidate",
        **kw,
    }


def request_code(api, django_capture_on_commit_callbacks) -> str:
    with django_capture_on_commit_callbacks(execute=True):
        response = api().post(REQ, payload())
    assert response.status_code == 202
    return re.search(r"\b(\d{6})\b", ConsoleProvider.outbox[-1].body).group(1)


def test_otp_login_happy_path(api, candidate, django_capture_on_commit_callbacks):
    code = request_code(api, django_capture_on_commit_callbacks)
    assert ConsoleProvider.outbox[-1].to == "priya.c@example.test"

    response = api().post(VERIFY, payload(code=code))

    assert response.status_code == 200, response.content
    assert response.json()["user"]["user_type"] == "candidate"


def test_code_is_single_use(api, candidate, django_capture_on_commit_callbacks):
    code = request_code(api, django_capture_on_commit_callbacks)
    assert api().post(VERIFY, payload(code=code)).status_code == 200
    again = api().post(VERIFY, payload(code=code))
    assert again.status_code == 400
    assert again.json()["code"] == "otp_invalid"


def test_expired_code_rejected(api, candidate, django_capture_on_commit_callbacks):
    code = request_code(api, django_capture_on_commit_callbacks)
    OtpCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert api().post(VERIFY, payload(code=code)).json()["code"] == "otp_invalid"


def test_wrong_attempts_lock_the_code(api, candidate, django_capture_on_commit_callbacks):
    code = request_code(api, django_capture_on_commit_callbacks)
    wrong = "000000" if code != "000000" else "111111"
    codes = [api().post(VERIFY, payload(code=wrong)).json()["code"] for _ in range(5)]
    assert codes[:4] == ["otp_invalid"] * 4
    assert codes[4] == "otp_locked"
    assert OtpCode.objects.get().attempts == 5  # counter committed, not rolled back
    assert api().post(VERIFY, payload(code=code)).json()["code"] == "otp_locked"


def test_new_request_invalidates_previous_code(api, candidate, django_capture_on_commit_callbacks):
    first = request_code(api, django_capture_on_commit_callbacks)
    second = request_code(api, django_capture_on_commit_callbacks)
    if first != second:
        assert api().post(VERIFY, payload(code=first)).json()["code"] == "otp_invalid"
    assert api().post(VERIFY, payload(code=second)).status_code == 200


def test_unknown_email_gets_same_answer_and_no_message(
    api, company_a, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        response = api().post(REQ, payload(email="nobody@example.test"))
    assert response.status_code == 202
    assert ConsoleProvider.outbox == []


def test_otp_request_rate_limited(api, candidate, settings, django_capture_on_commit_callbacks):
    settings.OTP_MAX_REQUESTS_PER_HOUR = 3
    for _ in range(3):
        request_code(api, django_capture_on_commit_callbacks)
    response = api().post(REQ, payload())
    assert response.status_code == 429
    assert response.json()["code"] == "otp_rate_limited"


def test_staff_cannot_request_portal_otp(api, company_a, make_user):
    make_user(company_a, email="staff@acme.example.test")
    response = api().post(REQ, payload(email="staff@acme.example.test", user_type="staff"))
    assert response.status_code == 400


def test_otp_and_message_stored_safely(api, candidate, django_capture_on_commit_callbacks):
    code = request_code(api, django_capture_on_commit_callbacks)
    assert OtpCode.objects.get().code_hash != code
    with connection.cursor() as cursor:
        cursor.execute("SELECT body, to_address FROM message_logs")
        body, to_address = cursor.fetchone()
    assert code not in body and body.startswith("enc:")
    assert "priya" not in to_address and to_address.startswith("enc:")
