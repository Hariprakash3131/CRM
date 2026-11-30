"""M7 fixtures: an agency client with a portal user, an agency job, candidates who passed
Round 2, each with a candidate portal login. All fictional."""

from __future__ import annotations

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.candidates.models import Candidate
from apps.interviews.models import Interview
from apps.jobs.models import Application
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401
from apps.platform.models import MessageLog, UserType


@pytest.fixture
def agency_job(company_a, staff, make_job, client_user):  # noqa: F811
    client, _ = client_user
    return make_job(company_a, staff["recruiter"], client=client, title="Backend Engineer")


@pytest.fixture
def finalists(company_a, staff, agency_job, make_user):  # noqa: F811
    """make(n) -> [(application, candidate_user)] at Round 2 passed, with Round 1 scores."""

    def _make(n=1, start=0):
        out = []
        for i in range(start, start + n):
            user = make_user(
                company_a, None, user_type=UserType.CANDIDATE, email=f"finalist{i}@example.test"
            )
            cand = Candidate.objects.create(
                company=company_a,
                full_name=f"Finalist {i}",
                email=f"finalist{i}@example.test",
                phone=f"+91987650{i:04d}",
                user=user,
                current_title="Python Developer",
                total_exp_months=40,
            )
            app = Application.objects.create(
                company=company_a,
                job=agency_job,
                candidate=cand,
                applied_at=timezone.now(),
                status="round2_passed",
                owner=staff["recruiter"],
            )
            Interview.objects.create(
                company=company_a,
                application=app,
                round="round1",
                kind="ai",
                status="completed",
                result="pass",
                score=Decimal(90 - 10 * i),
            )
            out.append((app, user))
        return out

    return _make


@pytest.fixture
def hr_slot(company_a, staff):  # noqa: F811
    from apps.interviews.models import InterviewSlot

    start = timezone.now() + timedelta(days=2)
    return InterviewSlot.objects.create(
        company=company_a,
        round="hr",
        interviewer=staff["hr"],
        start_at=start,
        end_at=start + timedelta(minutes=45),
    )


def otp_from_email(email: str) -> str:
    log = MessageLog.objects.filter(template__code="otp_offer_accept").order_by("-id").first()
    assert log is not None, "no offer OTP email"
    return re.search(r"\b(\d{6})\b", log.body).group(1)
