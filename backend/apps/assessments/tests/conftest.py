"""M6 fixtures. FakeJudge0 speaks the Judge0 batch API and really runs Python (id 71) in a
subprocess, so the client (base64, tokens, polling, verdicts) is exercised end to end."""

from __future__ import annotations

import base64
import itertools
import subprocess
import sys

import pytest
from django.utils import timezone

from apps.assessments import judge0
from apps.candidates.models import Candidate
from apps.jobs.models import Application
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401
from apps.platform.models import UserType

_ids = itertools.count(1)


class FakeJudge0:
    def __init__(self):
        self.subs: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.down = False
        self.internal_error = False

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if self.down:
            raise judge0.Judge0Unavailable("Judge0 unreachable: connection refused")
        if method == "POST":
            out = []
            for sub in body["submissions"]:
                token = f"tok-{next(_ids)}"
                self.subs[token] = sub
                out.append({"token": token})
            return out
        tokens = path.split("tokens=")[1].split("&")[0].split(",")
        return {"submissions": [self._run(t) for t in tokens]}

    def _run(self, token):
        sub = self.subs[token]
        if self.internal_error:
            return {
                "token": token,
                "status": {"id": 13, "description": "Internal Error"},
                "message": base64.b64encode(b"isolate failed").decode(),
            }
        code = base64.b64decode(sub["source_code"]).decode()
        stdin = base64.b64decode(sub["stdin"]).decode()
        try:
            p = subprocess.run(
                [sys.executable, "-c", code],
                input=stdin,
                capture_output=True,
                text=True,
                timeout=sub["cpu_time_limit"],
            )
        except subprocess.TimeoutExpired:
            return {"token": token, "status": {"id": 5, "description": "Time Limit Exceeded"}}
        status = 3 if p.returncode == 0 else 11
        enc = lambda s: base64.b64encode(s.encode()).decode() if s else None  # noqa: E731
        return {
            "token": token,
            "status": {"id": status},
            "stdout": enc(p.stdout),
            "stderr": enc(p.stderr),
            "time": "0.01",
            "memory": 3000,
        }


@pytest.fixture
def fake_judge0(monkeypatch):
    fake = FakeJudge0()
    monkeypatch.setattr(judge0, "_request", fake)
    return fake


@pytest.fixture
def job(company_a, staff, make_job):  # noqa: F811
    return make_job(company_a, staff["recruiter"])


@pytest.fixture
def round1_passed(company_a, staff, job, make_user):  # noqa: F811
    def _make(n: int):
        out = []
        for i in range(n):
            user = make_user(
                company_a, None, user_type=UserType.CANDIDATE, email=f"coder{i}@example.test"
            )
            cand = Candidate.objects.create(
                company=company_a, full_name=f"Coder {i}", email=f"coder{i}@example.test", user=user
            )
            app = Application.objects.create(
                company=company_a,
                job=job,
                candidate=cand,
                applied_at=timezone.now(),
                status="round1_passed",
                owner=staff["recruiter"],
            )
            out.append((app, user))
        return out

    return _make


SUM_PROBLEM = {
    "kind": "coding",
    "title": "Sum of a list",
    "statement": "Read n numbers on one line and print their sum.",
    "starter_code": {"71": "nums = list(map(int, input().split()))\n"},
    "allowed_languages": [71],
    "order": 1,
    "weight": 3,
    "max_score": 100,
    "time_limit_s": "2.0",
    "test_cases": [
        {"input": "1 2 3", "expected_output": "6", "is_hidden": False, "weight": 1, "order": 1},
        {"input": "10 -4", "expected_output": "6", "is_hidden": False, "weight": 1, "order": 2},
        {"input": "", "expected_output": "0", "is_hidden": True, "weight": 2, "order": 3},
        {
            "input": "1000000 2000000",
            "expected_output": "3000000",
            "is_hidden": True,
            "weight": 2,
            "order": 4,
        },
    ],
}
GOOD = """import sys
# add the numbers
line = sys.stdin.read()
values = []
for part in line.split():
    values.append(int(part))
total = 0
for v in values:
    total = total + v
print(total)
"""
COPIED = (
    GOOD.replace("values", "nums")
    .replace("total", "acc")
    .replace("# add the numbers", "# my own solution")
)
VISIBLE_ONLY = """import sys
data = sys.stdin.read().split()
print(6)
"""
