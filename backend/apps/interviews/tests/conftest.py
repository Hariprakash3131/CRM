"""M5 fixtures: a candidate who passed the aptitude test, with a portal login and a parsed CV."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.candidates.models import Candidate, CandidateFile
from apps.candidates.tests.conftest import SCREEN_JOB, strong_cv
from apps.interviews.models import Interview, InterviewSlot
from apps.jobs.models import Application
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401
from apps.platform.models import UserType


@pytest.fixture
def job(company_a, staff, make_job):  # noqa: F811
    return make_job(company_a, staff["recruiter"], **SCREEN_JOB)


@pytest.fixture
def passed(company_a, staff, job, make_user):  # noqa: F811
    """(application, candidate_user, round1 interview pending slot)."""
    user = make_user(company_a, None, user_type=UserType.CANDIDATE, email="nila.k@example.test")
    cand = Candidate.objects.create(
        company=company_a,
        full_name="Nila Krishnan",
        email="nila.k@example.test",
        phone="+919876511111",
        user=user,
    )
    CandidateFile.objects.create(
        company=company_a,
        candidate=cand,
        path="x/cv.pdf",
        original_name="cv.pdf",
        mime="application/pdf",
        parse_status="parsed",
        extracted_text="\n".join(strong_cv()),
    )
    app = Application.objects.create(
        company=company_a,
        job=job,
        candidate=cand,
        applied_at=timezone.now(),
        status="aptitude_passed",
        owner=staff["recruiter"],
    )
    itv = Interview.objects.create(
        company=company_a, application=app, round="round1", kind="ai", status="pending_slot"
    )
    return app, user, itv


@pytest.fixture
def ai_slots(company_a, job):
    start = timezone.now() + timedelta(days=1)
    return [
        InterviewSlot.objects.create(
            company=company_a,
            round="round1",
            job=job,
            start_at=start + timedelta(hours=i),
            end_at=start + timedelta(hours=i, minutes=30),
        )
        for i in range(4)
    ]


def strong_answer(question) -> str:
    words = f"{question.text} {' '.join(question.expected_points)}"
    return (
        f"In my project we used this well. {words}. I built the feature, measured it, logged "
        "every step, reproduced the failing case, fixed the root cause and verified the result "
        "with tests. For example we cut the response time by half and documented what we would "
        "do differently next time for the team."
    )
