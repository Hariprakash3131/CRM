"""M2 test helpers. All people, companies and CVs are fictional (rule 10)."""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.hiring.models import Client, ClientUser
from apps.jobs.models import Job
from apps.jobs.services import jobs as job_service
from seed.files import make_pdf


def cv_lines(name: str, email: str, phone: str = "+91 98765 43210") -> list[str]:
    return [
        name,
        f"{email} | {phone} | Chennai",
        "Python developer with 3 years 4 months of experience.",
        "Skills: Python, Django, REST APIs, MySQL, Git",
        "Built a leave management API used by 400 staff.",
    ]


def cv_pdf(name: str = "Kavya Ramesh", email: str = "kavya.r@example.test", **kw) -> bytes:
    return make_pdf(cv_lines(name, email, **kw))


def cv_upload(name: str = "Kavya Ramesh", email: str = "kavya.r@example.test", filename="cv.pdf"):
    return SimpleUploadedFile(filename, cv_pdf(name, email), content_type="application/pdf")


JOB_FIELDS = {
    "title": "Python Developer",
    "description": "Build REST APIs with Django for our hiring platform.",
    "skills": [
        {"name": "Python", "required": True},
        {"name": "Django", "required": True},
        {"name": "MySQL", "required": False},
    ],
    "min_exp_months": 24,
    "max_exp_months": 60,
    "qualification": "B.E. / B.Tech",
    "salary_min": 600000,
    "salary_max": 1200000,
    "location": "Chennai",
    "work_mode": "hybrid",
    "openings": 2,
}


@pytest.fixture
def make_job(db):
    def _make(company, owner, *, status: str = "open", approver=None, **over) -> Job:
        fields = {**JOB_FIELDS, **over}
        job = Job.objects.create(
            company=company,
            owner=owner,
            slug=job_service.unique_slug(company, fields["title"]),
            **fields,
        )
        if status in ("pending_approval", "open", "on_hold"):
            job_service.submit(job, actor=owner)
        if status in ("open", "on_hold"):
            job_service.decide(job, actor=approver or owner, approve=True)
        if status == "on_hold":
            job_service.hold(job, actor=owner)
        job.refresh_from_db()
        return job

    return _make


@pytest.fixture
def staff(company_a, make_user):
    """Users of company A by role."""
    return {
        "admin": make_user(company_a, "Admin"),
        "hr": make_user(company_a, "HR Manager"),
        "recruiter": make_user(company_a, "Recruiter"),
        "recruiter2": make_user(company_a, "Recruiter"),
        "interviewer": make_user(company_a, "Interviewer"),
    }


@pytest.fixture
def client_user(company_a, make_user):
    """An agency client of company A, with one portal user."""
    client = Client.objects.create(company=company_a, name="Initech Retail (fictional)")
    user = make_user(company_a, "Client", user_type="client")
    ClientUser.objects.create(company=company_a, client=client, user=user)
    return client, user
