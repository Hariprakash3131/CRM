"""AI screening pipeline: done-check, weights/cutoffs maths, messages, evidence rule, OCR."""

from decimal import Decimal

import pytest

from apps.ai_engine import service as ai
from apps.ai_engine.models import AIResult
from apps.candidates.models import (
    CandidateSkill,
    ScreeningResult,
    StatusHistory,
    TimelineEvent,
)
from apps.candidates.services import ocr, screening
from apps.jobs.services.applications import Consent, submit_application
from apps.platform.models import MessageLog, Notification
from apps.platform.services.company_settings import update_settings

from .conftest import SCREEN_JOB, cv_file, strong_cv, weak_cv

pytestmark = pytest.mark.django_db


def messages_for(app):
    return list(
        MessageLog.objects.filter(related_type="application", related_id=app.pk)
        .select_related("template")
        .values_list("template__code", "channel", "status")
    )


def test_sample_cv_gets_match_with_reasons_and_shortlist_email(screen_job, apply_cv):
    """P5 done: a sample CV produces a match % with reasons and the right email."""
    app = apply_cv(
        screen_job,
        strong_cv(),
        name="Asha Raman",
        email="asha.raman@example.test",
        phone="90000 00001",
    )
    result = ScreeningResult.objects.get(application=app)
    assert result.score >= 60 and result.decision == result.final_decision == "shortlisted"
    assert result.reason
    assert result.matched_skills == ["Python", "Django", "REST APIs", "MySQL", "Git"]
    assert result.missing_skills == [] and result.experience_gap_months == 0
    text_lines = {ln.strip() for ln in cv_file(app.candidate).extracted_text.splitlines()}
    assert result.evidence and all(e in text_lines for e in result.evidence)
    assert result.weights == {
        "skills": 40,
        "experience": 25,
        "projects": 15,
        "qualification": 10,
        "other": 10,
    }
    assert result.score == pytest.approx(
        Decimal(str(round(sum(result.breakdown.values()), 2))), abs=Decimal("0.01")
    )
    assert result.ai_result.function == "match_job" and result.ai_result.status == "ok"

    assert app.status == "shortlisted"
    flow = list(StatusHistory.objects.filter(application=app).values_list("to_status", flat=True))
    assert flow == ["applied", "screened", "shortlisted"]
    kinds = set(
        TimelineEvent.objects.filter(candidate=app.candidate).values_list("kind", flat=True)
    )
    assert {"applied", "cv_parsed", "screened"} <= kinds

    sent = messages_for(app)
    assert ("application_received", "email", "sent") in sent
    assert ("screening_shortlisted", "email", "sent") in sent
    assert ("screening_shortlisted", "whatsapp", "sent") in sent
    assert not any(code == "screening_not_qualified" for code, *_ in sent)

    # profile built from the CV
    cand = app.candidate
    assert {"python", "django"} <= set(cand.skills.values_list("normalized", flat=True))
    assert cand.total_exp_months == 40 and cand.experience.get().is_current
    assert cand.education.get().degree == "B.E" and cand.projects.count() == 2
    assert cv_file(cand).parse_status == "parsed"


def test_weak_cv_is_not_qualified_and_gets_regret_email(screen_job, apply_cv):
    app = apply_cv(
        screen_job, weak_cv(), name="Ravi Kumar", email="ravi.k@example.test", phone="90000 00002"
    )
    result = ScreeningResult.objects.get(application=app)
    assert result.score < 40 and result.final_decision == "not_qualified"
    assert "Python" in result.missing_skills and result.experience_gap_months == 18
    assert app.status == "not_qualified"
    sent = messages_for(app)
    assert ("screening_not_qualified", "email", "sent") in sent
    assert not any(code == "screening_shortlisted" for code, *_ in sent)


def test_recruiter_review_band_sends_no_message(screen_job, apply_cv):
    screen_job.cutoffs = {"shortlist": 90, "review": 0}  # every score below 90 -> review
    screen_job.save()
    app = apply_cv(screen_job, weak_cv(), name="Ravi Kumar", email="ravi.k@example.test")
    assert ScreeningResult.objects.get(application=app).final_decision == "recruiter_review"
    assert app.status == "screened"
    assert [c for c, *_ in messages_for(app)] == ["application_received"]


# ---------------------------------------------------------------- weights / cutoffs maths


@pytest.mark.parametrize(
    "score,expected",
    [
        (100, "shortlisted"),
        (60, "shortlisted"),
        (59.99, "recruiter_review"),
        (40, "recruiter_review"),
        (39.99, "not_qualified"),
        (0, "not_qualified"),
    ],
)
def test_default_cutoffs(score, expected):
    assert screening.decide(score, {"shortlist": 60, "review": 40}) == expected


def test_cutoffs_and_weights_come_from_settings_then_job(company_a, staff, screen_job):
    assert screening.cutoffs_for(screen_job) == {"shortlist": 60, "review": 40}
    assert screening.weights_for(screen_job)["skills"] == 40
    update_settings(
        company_a,
        {
            "screening.cutoffs": {"shortlist": 70, "review": 50},
            "screening.weights": {
                "skills": 50,
                "experience": 20,
                "projects": 10,
                "qualification": 10,
                "other": 10,
            },
        },
        staff["admin"],
    )
    screen_job.refresh_from_db()
    assert screening.cutoffs_for(screen_job) == {"shortlist": 70, "review": 50}
    assert screening.weights_for(screen_job)["skills"] == 50
    screen_job.cutoffs = {"shortlist": 80, "review": 30}
    screen_job.screening_weights = {
        "skills": 100,
        "experience": 0,
        "projects": 0,
        "qualification": 0,
        "other": 0,
    }
    assert screening.cutoffs_for(screen_job) == {"shortlist": 80, "review": 30}
    assert screening.weights_for(screen_job)["skills"] == 100


def test_job_weights_are_used_for_the_score(screen_job, apply_cv):
    screen_job.screening_weights = {
        "skills": 100,
        "experience": 0,
        "projects": 0,
        "qualification": 0,
        "other": 0,
    }
    screen_job.save()
    app = apply_cv(screen_job, weak_cv(), name="Ravi Kumar", email="ravi.k@example.test")
    r = ScreeningResult.objects.get(application=app)
    assert r.weights["skills"] == 100
    assert set(r.breakdown.values()) - {0} <= {float(r.score)}
    assert float(r.score) == pytest.approx(r.breakdown["skills"], abs=0.01)


# ---------------------------------------------------------------- no score without evidence


def test_ai_result_without_evidence_is_never_stored(screen_job, apply_cv, monkeypatch):
    def no_evidence(*a, **kw):
        row = AIResult.objects.create(
            company=screen_job.company,
            function="match_job",
            model="test",
            prompt_version="match_job/v1",
            status="ok",
        )
        return ai.AIOutcome(
            {
                "score": 90,
                "reason": "Great",
                "evidence": [],
                "breakdown": {},
                "weights": {},
                "matched_skills": [],
                "missing_skills": [],
                "experience_gap_months": 0,
            },
            row,
        )

    monkeypatch.setattr(screening.ai, "match_job", no_evidence)
    app = apply_cv(screen_job, strong_cv(), name="Asha Raman", email="asha.raman@example.test")
    assert not ScreeningResult.objects.exists()
    assert app.status == "applied"
    assert TimelineEvent.objects.filter(application=app, kind="screening_failed").exists()


def test_invalid_ai_output_leaves_application_for_a_person(screen_job, apply_cv, monkeypatch):
    def invalid(*a, **kw):
        raise ai.AIInvalidOutput("evidence missing after retry")

    monkeypatch.setattr(screening.ai, "match_job", invalid)
    app = apply_cv(screen_job, strong_cv(), name="Asha Raman", email="asha.raman@example.test")
    assert app.status == "applied" and not ScreeningResult.objects.exists()


# ---------------------------------------------------------------- re-use, scanned CVs, blind AI


def test_cv_parsed_once_for_two_applications(company_a, staff, screen_job, make_job, apply_cv):
    other = make_job(company_a, staff["recruiter"], **{**SCREEN_JOB, "title": "Django Developer"})
    apply_cv(screen_job, strong_cv(), name="Asha Raman", email="asha.raman@example.test")
    app2 = submit_application(
        company_a,
        other,
        full_name="Asha Raman",
        email="asha.raman@example.test",
        cv=None,
        consent=Consent(basis="applicant_form"),
    )
    assert screening.screen_application(app2.application.pk) == "shortlisted"
    assert AIResult.objects.filter(function="parse_resume").count() == 1
    assert ScreeningResult.objects.count() == 2


def test_scanned_cv_without_ocr_waits_for_recruiter(screen_job, apply_cv, settings):
    settings.AZURE_DOC_INTELLIGENCE_ENDPOINT = ""
    app = apply_cv(screen_job, [" "], name="Scan Person", email="scan.p@example.test")
    assert cv_file(app.candidate).parse_status == "needs_ocr"
    assert app.status == "applied" and not ScreeningResult.objects.exists()
    assert Notification.objects.filter(user=screen_job.owner, kind="cv_needs_ocr").exists()


def test_scanned_cv_goes_through_document_intelligence(screen_job, apply_cv, monkeypatch):
    text = "\n".join(strong_cv())
    monkeypatch.setattr(ocr, "read_text", lambda content: text)
    app = apply_cv(screen_job, [" "], name="Asha Raman", email="asha.raman@example.test")
    f = cv_file(app.candidate)
    assert f.ocr_used and f.parse_status == "parsed" and app.status == "shortlisted"


def test_document_intelligence_rest_calls(settings, monkeypatch):
    import io
    import json

    settings.AZURE_DOC_INTELLIGENCE_ENDPOINT = "https://di.example.test"
    settings.AZURE_DOC_INTELLIGENCE_KEY = "k"
    calls = []

    class Resp(io.BytesIO):
        def __init__(self, body=b"", headers=None):
            super().__init__(body)
            self.headers = headers or {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout):
        calls.append((req.get_method(), req.full_url, req.get_header("Ocp-apim-subscription-key")))
        if req.get_method() == "POST":
            return Resp(headers={"Operation-Location": "https://di.example.test/op/1"})
        body = {"status": "succeeded", "analyzeResult": {"content": "Scanned text"}}
        return Resp(json.dumps(body).encode())

    monkeypatch.setattr(ocr.urllib.request, "urlopen", urlopen)
    assert ocr.read_text(b"%PDF-scan", poll_every=0) == "Scanned text"
    assert calls[0][0] == "POST" and "prebuilt-read:analyze" in calls[0][1] and calls[0][2] == "k"
    assert calls[1] == ("GET", "https://di.example.test/op/1", "k")


def test_blind_job_screens_blind(screen_job, apply_cv, monkeypatch):
    seen = {}
    real = ai.match_job

    def spy(*a, **kw):
        seen["blind"] = kw["blind"]
        return real(*a, **kw)

    monkeypatch.setattr(screening.ai, "match_job", spy)
    screen_job.blind_mode = True
    screen_job.save()
    apply_cv(screen_job, strong_cv(), name="Asha Raman", email="asha.raman@example.test")
    assert seen["blind"] is True


def test_manual_skills_survive_reparse(screen_job, apply_cv):
    app = apply_cv(screen_job, strong_cv(), name="Asha Raman", email="asha.raman@example.test")
    CandidateSkill.objects.create(
        company=app.company,
        candidate=app.candidate,
        name="Kafka",
        normalized="kafka",
        source="manual",
    )
    screening.save_profile(
        app.candidate, {"skills": ["Python"], "experience": [], "education": [], "projects": []}
    )
    assert set(app.candidate.skills.values_list("normalized", flat=True)) == {"kafka", "python"}
