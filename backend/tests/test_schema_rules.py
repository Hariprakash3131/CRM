"""Whole-schema rules from CLAUDE.md, checked on every model of every module."""

from django.apps import apps

from apps.platform.models import Company
from common.models import CompanyScopedModel
from common.statuses import MAIN_FLOW, SIDE_STATUSES, CandidateStatus, JobStatus

PROJECT_APPS = {
    "platform",
    "jobs",
    "candidates",
    "ai_engine",
    "chatbot",
    "aptitude",
    "interviews",
    "assessments",
    "hiring",
    "analytics",
}
# Indexes that deliberately do not start with company: staff login looks a user up by email
# hash before the company is known.
INDEX_EXCEPTIONS = {
    "ix_user_email_hash",
    # Celery beat jobs scan every company at once (reminders, expiry, retention, timers);
    # a company-first index cannot serve those queries.
    "ix_interview_beat",
    "ix_offer_clock",
    "ix_attempt_deadline",
    "ix_asm_attempt_deadline",
    "ix_joining_reminder",
    "ix_violation_retention",
}


def project_models():
    return [m for m in apps.get_models() if m._meta.app_label in PROJECT_APPS]


def test_every_table_has_company_id():
    missing = [
        m._meta.db_table
        for m in project_models()
        if m is not Company and not issubclass(m, CompanyScopedModel)
    ]
    assert missing == []


def test_every_index_starts_with_company():
    bad = [
        f"{m._meta.db_table}.{ix.name}"
        for m in project_models()
        for ix in m._meta.indexes
        if ix.fields[0] != "company" and ix.name not in INDEX_EXCEPTIONS
    ]
    assert bad == []


def test_table_names_are_unique_and_explicit():
    models = project_models()
    names = [m._meta.db_table for m in models]
    assert len(names) == len(set(names))
    # Every table is named as in the build guide, never Django's default "<app>_<model>".
    defaults = [
        m._meta.db_table
        for m in models
        if m._meta.db_table == f"{m._meta.app_label}_{m._meta.model_name}"
    ]
    assert defaults == []


def test_candidate_statuses_exactly_as_brief():
    brief_main = (
        "Applied → Profile complete → Screened → Shortlisted → Aptitude invited → "
        "Aptitude passed → Round 1 scheduled → Round 1 passed → Round 2 passed → "
        "Client approved → HR interview → Selected → Offer sent → Offer accepted → Joined"
    )
    brief_side = (
        "Not qualified, Rejected, On hold, Withdrawn, Offer declined, No-show, "
        "Under integrity review"
    )
    assert " → ".join(CandidateStatus(s).label for s in MAIN_FLOW) == brief_main
    assert ", ".join(CandidateStatus(s).label for s in SIDE_STATUSES) == brief_side
    assert len(CandidateStatus.values) == len(MAIN_FLOW) + len(SIDE_STATUSES)


def test_job_statuses_exactly_as_brief():
    assert [JobStatus(s).label for s in JobStatus.values] == [
        "Draft",
        "Pending approval",
        "Open",
        "On hold",
        "Closed",
    ]
