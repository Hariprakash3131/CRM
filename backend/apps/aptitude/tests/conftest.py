"""M4 fixtures: fictional candidates, a question bank and a test."""

from __future__ import annotations

import re

import pytest
from django.utils import timezone

from apps.aptitude.models import AptitudeTest, Question
from apps.candidates.models import Candidate
from apps.jobs.models import Application
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401
from apps.platform.models import MessageLog

COUNTS = {"easy": 3, "medium": 2, "hard": 1}


@pytest.fixture
def bank(company_a):
    """6 easy, 4 medium, 2 hard MCQs; correct answer is always option index 1 ("right")."""
    out = []
    for difficulty, n in (("easy", 6), ("medium", 4), ("hard", 2)):
        for i in range(n):
            out.append(
                Question.objects.create(
                    company=company_a,
                    topic="quantitative",
                    difficulty=difficulty,
                    text=f"{difficulty} question {i}",
                    options=["wrong", "right", "no", "nope"],
                    answer=[1],
                )
            )
    return out


@pytest.fixture
def apt_test(company_a, bank):
    return AptitudeTest.objects.create(
        company=company_a,
        name="General aptitude",
        duration_min=30,
        counts_by_difficulty=COUNTS,
        pass_percent=50,
        validity_hours=72,
    )


@pytest.fixture
def shortlisted(company_a, staff, make_job):  # noqa: F811
    job = make_job(company_a, staff["recruiter"])

    def _make(n=1):
        apps = []
        for i in range(n):
            cand = Candidate.objects.create(
                company=company_a,
                full_name=f"Test Taker {i}",
                email=f"taker{i}@example.test",
                phone=f"+9190000100{i:02d}",
            )
            apps.append(
                Application.objects.create(
                    company=company_a,
                    job=job,
                    candidate=cand,
                    applied_at=timezone.now(),
                    status="shortlisted",
                    owner=staff["recruiter"],
                )
            )
        return apps

    return _make


def token_from_email(application) -> str:
    log = (
        MessageLog.objects.filter(
            template__code="aptitude_invite", channel="email", related_type="testinvite"
        )
        .filter(related_id=application.test_invites.get().pk)
        .order_by("-id")
        .first()
    )
    # the emailed link must open the frontend route /portal/tests/:token
    return re.search(r"/portal/tests/([\w-]+)", log.body).group(1)


class Taker:
    """Drives the portal API like the browser would."""

    def __init__(self, api, token):
        self.c, self.token = api(), token
        self.attempt_id = None

    def get(self):
        r = self.c.get(f"/api/v1/portal/tests/{self.token}/")
        self.attempt_id = r.data.get("attempt_id") if r.status_code == 200 else None
        return r

    def upload_id_photo(self):
        r = self.post_a("clip-url", {"kind": "id_photo", "content_type": "image/jpeg"})
        put = self.c.generic(
            "PUT", r.data["url"], b"\xff\xd8 fictional photo", content_type="image/jpeg"
        )
        assert put.status_code == 201
        return r.data["path"]

    def precheck(self, **over):
        body = {
            "camera": True,
            "microphone": True,
            "screen_share": True,
            "fullscreen": True,
            "id_photo_path": self.upload_id_photo(),
            "id_match_score": 0.91,
            **over,
        }
        return self.c.post(f"/api/v1/portal/tests/{self.token}/precheck/", body, format="json")

    def consent(self, rules=True, recording=True):
        return self.c.post(
            f"/api/v1/portal/tests/{self.token}/consent/",
            {"rules_accepted": rules, "recording": recording},
            format="json",
        )

    def start(self):
        return self.c.post(f"/api/v1/portal/tests/{self.token}/start/")

    def ready(self):
        self.get()
        assert self.precheck().status_code == 200
        assert self.consent().status_code == 200
        r = self.start()
        assert r.status_code == 200, r.data
        return r.data

    def post_a(self, what, body=None):
        return self.c.post(
            f"/api/v1/portal/attempts/{self.attempt_id}/{what}/",
            body or {},
            format="json",
            HTTP_X_TEST_TOKEN=self.token,
        )

    def answer(self, q, option_display_index):
        return self.post_a(
            "answers", {"question": q["id"], "answer": option_display_index, "time_ms": 4000}
        )

    def answer_right(self, q):
        return self.answer(q, q["options"].index("right"))

    def answer_wrong(self, q):
        return self.answer(q, q["options"].index("wrong"))

    def violate(self, kind):
        return self.post_a("violations", {"kind": kind})

    def submit(self):
        return self.post_a("submit")
