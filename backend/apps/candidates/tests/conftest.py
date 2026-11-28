"""M3 fixtures. Fictional people and CVs only (rule 10)."""

from __future__ import annotations

import pytest

from apps.candidates.models import Candidate, CandidateFile
from apps.jobs.services.applications import Consent, CvUpload, submit_application
from apps.jobs.tests.conftest import client_user, make_job, staff  # noqa: F401 (fixtures)
from seed.files import make_pdf

SCREEN_JOB = {
    "title": "Python Developer",
    "description": "Build REST APIs with Django and MySQL.",
    "skills": [
        {"name": "Python", "required": True},
        {"name": "Django", "required": True},
        {"name": "REST APIs", "required": True},
        {"name": "MySQL", "required": True},
        {"name": "Git", "required": False},
    ],
    "min_exp_months": 24,
    "max_exp_months": 60,
    "qualification": "B.E / B.Tech / MCA",
    "location": "Chennai",
    "salary_min": None,
    "salary_max": None,
}


def strong_cv(name="Asha Raman", email="asha.raman@example.test", phone="+91 90000 00001"):
    return [
        name,
        f"Email: {email} | Phone: {phone} | Chennai",
        "SUMMARY",
        "Python Developer with 3 years 4 months of experience.",
        "SKILLS",
        "Python, Django, REST APIs, MySQL, Git, Docker",
        "EXPERIENCE",
        "Bluepeak Software (fictional) - Python Developer (Jul 2023 - Present)",
        "Built Django REST APIs on MySQL used by 40 internal teams.",
        "EDUCATION",
        "B.E, Coastal Institute of Technology (fictional) (2022)",
        "PROJECTS",
        "Hiring tracker: built with Python, Django and MySQL.",
        "Leave planner: REST APIs with Django.",
    ]


def weak_cv(name="Ravi Kumar", email="ravi.k@example.test", phone="+91 90000 00002"):
    return [
        name,
        f"Email: {email} | Phone: {phone} | Madurai",
        "SUMMARY",
        "Graphic designer with 0 years 6 months of experience.",
        "SKILLS",
        "Photoshop, Illustrator",
        "EXPERIENCE",
        "Pixel Studio (fictional) - Designer (Jan 2026 - Present)",
    ]


@pytest.fixture
def screen_job(company_a, staff, make_job):  # noqa: F811
    return make_job(company_a, staff["recruiter"], **SCREEN_JOB)


@pytest.fixture
def apply_cv(django_capture_on_commit_callbacks):
    """apply_cv(job, lines, name=..., email=...) -> Application, with the pipeline run."""

    def _apply(job, lines, *, name, email, phone="", run=True):
        def go():
            return submit_application(
                job.company,
                job,
                full_name=name,
                email=email,
                phone=phone,
                cv=CvUpload(make_pdf(lines), "cv.pdf"),
                consent=Consent(basis="applicant_form"),
            ).application

        if not run:
            return go()
        with django_capture_on_commit_callbacks(execute=True):
            app = go()
        app.refresh_from_db()
        return app

    return _apply


def cv_file(candidate: Candidate) -> CandidateFile:
    return candidate.files.get()
