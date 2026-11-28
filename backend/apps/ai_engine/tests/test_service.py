"""Shared AI service: done-check, validation + retry, failures, usage, fake mode, transport."""

import io
import json
from decimal import Decimal
from pathlib import Path

import pytest

from apps.ai_engine import service
from apps.ai_engine.models import AIResult, AIUsageDaily, SkillEmbedding
from apps.candidates.services.cv_text import extract_text
from seed.files import make_docx, make_pdf

from .conftest import JOB, SAMPLE_CV

pytestmark = pytest.mark.django_db


def good_match_json(**over):
    data = {
        "components": {
            "skills": 80,
            "experience": 100,
            "projects": 70,
            "qualification": 100,
            "other": 100,
        },
        "matched_skills": ["Python", "Django", "REST APIs"],
        "candidate_experience_months": 40,
        "reason": "Strong Python and Django background; MySQL not shown.",
        "evidence": ["Python, Django, REST APIs, Docker, Redis"],
    }
    data.update(over)
    return json.dumps(data)


# ------------------------------------------------------------------ done-check


@pytest.mark.parametrize("maker", [make_pdf, make_docx])
def test_match_job_on_sample_cv_file(company_a, maker):
    """P3 done: score, matched/missing skills, experience gap and CV evidence lines, saved."""
    content = maker(SAMPLE_CV.splitlines())
    text = extract_text(content, filename="cv.pdf" if maker is make_pdf else "cv.docx")
    outcome = service.match_job(company_a, job=JOB, cv_text=text)
    d = outcome.data
    assert d["matched_skills"] == ["Python", "Django", "REST APIs"]
    assert d["missing_skills"] == ["MySQL", "Git"]
    assert d["candidate_experience_months"] == 40 and d["experience_gap_months"] == 0
    assert 0 < d["score"] <= 100
    assert d["score"] == pytest.approx(sum(d["breakdown"].values()), abs=0.01)
    lines = {ln.strip() for ln in text.splitlines()}
    assert d["evidence"] and all(e in lines for e in d["evidence"])  # real CV lines
    assert d["reason"]

    saved = AIResult.objects.get(pk=outcome.result.pk)
    assert saved.function == "match_job" and saved.status == "ok"
    assert saved.score == Decimal(str(d["score"])).quantize(Decimal("0.01"))
    assert saved.reason == d["reason"] and saved.evidence == d["evidence"]
    assert saved.output["missing_skills"] == ["MySQL", "Git"]
    assert saved.model == "fake-ai-v1" and saved.prompt_version == "match_job/v1"
    assert saved.input_tokens > 0


def test_experience_gap_and_weights(company_a):
    junior = SAMPLE_CV.replace("3 years 4 months", "0 years 10 months")
    d = service.match_job(
        company_a,
        job=JOB,
        cv_text=junior,
        weights={"skills": 100, "experience": 0, "projects": 0, "qualification": 0, "other": 0},
    ).data
    assert d["experience_gap_months"] == 14
    assert d["score"] == d["components"]["skills"]  # only skills weighted


def test_fake_mode_is_deterministic(company_a):
    first = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV).data
    second = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV).data
    assert first == second
    q = service.generate_questions(company_a, job=JOB, cv_text=SAMPLE_CV, count=10).data
    assert len(q["questions"]) == 10
    assert {x["source"] for x in q["questions"]} == {"job", "cv"}


def test_parse_resume(company_a):
    d = service.parse_resume(company_a, cv_text=SAMPLE_CV).data
    assert {"Python", "Django"} <= set(d["skills"])
    assert d["total_experience_months"] == 40
    assert d["experience"][0]["is_current"] is True
    assert "gender" not in json.dumps(d).lower()


def test_score_answer_and_follow_up(company_a):
    strong = service.score_answer(
        company_a,
        question="How do you make a Django API fast?",
        expected_points=["Database indexes", "Caching with Redis", "Avoid N+1 queries"],
        answer="In my project we used Redis caching and added database indexes. We also "
        "removed N+1 queries with select_related, which cut response time in half.",
    )
    weak = service.score_answer(
        company_a,
        question="How do you make a Django API fast?",
        expected_points=["Database indexes"],
        answer="Not sure.",
    )
    assert strong.data["score"] > weak.data["score"]
    assert strong.data["follow_up"] is None and weak.data["follow_up"]
    answer = strong.result.output and strong.data["evidence"]
    assert answer and all("Redis" in e or "N+1" in e or "indexes" in e for e in answer)
    assert set(strong.data["dimensions"]) == {
        "technical",
        "problem_solving",
        "practical",
        "communication",
        "confidence",
    }


def test_chat_reply_languages_and_handover(company_a):
    ta = service.chat_reply(company_a, message="வணக்கம்", language="ta", next_slot="education")
    assert "கல்வி" in ta.data["reply"] and ta.data["handover"] is False
    detail = service.chat_reply(
        company_a, message="5 years", language="en", next_slot="experience", following_slot="skills"
    )
    assert detail.data["extracted"] == {"experience": "5 years"}
    unsure = service.chat_reply(
        company_a, message="Do you sponsor visas?", language="en", next_slot="skills"
    )
    assert unsure.data["handover"] is True


def test_hire_confidence(company_a):
    d = service.hire_confidence(
        company_a,
        job=JOB,
        summary={
            "screening_score": 78,
            "aptitude_percent": 72,
            "round1_score": 81,
            "round2_percent": 75,
            "integrity_score": 95,
        },
    ).data
    assert d["recommendation"] in ("hire", "strong_hire") and d["evidence"]


# ------------------------------------------------------------------ validation + retry


def test_missing_reason_is_rejected_after_one_retry(company_a, azure_mode, monkeypatch):
    calls = []

    def send(messages):
        calls.append(messages)
        return good_match_json(reason=""), 100, 20

    monkeypatch.setattr(service, "_send", send)
    with pytest.raises(service.AIInvalidOutput) as err:
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    assert len(calls) == 2  # first try + exactly one retry
    assert "rejected" in calls[1][-1]["content"]
    row = err.value.result
    assert row.status == "invalid" and row.input_tokens == 200 and "reason" in row.error


def test_missing_evidence_rejected(company_a, azure_mode, monkeypatch):
    monkeypatch.setattr(service, "_send", lambda m: (good_match_json(evidence=[]), 10, 10))
    with pytest.raises(service.AIInvalidOutput):
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)


def test_invented_evidence_rejected_then_retry_succeeds(company_a, azure_mode, monkeypatch):
    replies = iter(
        [
            good_match_json(evidence=["10 years at a big tech company"]),  # not in the CV
            good_match_json(),
        ]
    )
    monkeypatch.setattr(service, "_send", lambda m: (next(replies), 100, 30))
    outcome = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    assert outcome.result.status == "ok"
    assert outcome.result.input_tokens == 200  # both attempts counted
    assert outcome.data["missing_skills"] == ["MySQL", "Git"]


def test_skill_not_in_job_rejected(company_a, azure_mode, monkeypatch):
    monkeypatch.setattr(
        service, "_send", lambda m: (good_match_json(matched_skills=["Kubernetes"]), 10, 10)
    )
    with pytest.raises(service.AIInvalidOutput):
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)


def test_not_json_is_rejected(company_a, azure_mode, monkeypatch):
    monkeypatch.setattr(service, "_send", lambda m: ("Sure! Here is the match.", 10, 10))
    with pytest.raises(service.AIInvalidOutput):
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)


def test_timeout_retries_once_then_service_error(company_a, azure_mode, monkeypatch):
    calls = []

    def send(messages):
        calls.append(1)
        raise service.AIServiceError("Azure OpenAI unreachable: timed out")

    monkeypatch.setattr(service, "_send", send)
    with pytest.raises(service.AIServiceError) as err:
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    assert len(calls) == 2 and err.value.result.status == "error"


# ------------------------------------------------------------------ usage + cost


def test_usage_totals_per_company(company_a, company_b, azure_mode, monkeypatch, settings):
    settings.AI_PRICE_INR_PER_1K_INPUT = "1.0"
    settings.AI_PRICE_INR_PER_1K_OUTPUT = "2.0"
    monkeypatch.setattr(service, "_send", lambda m: (good_match_json(), 1000, 500))
    for _ in range(3):
        service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    service.match_job(company_b, job=JOB, cv_text=SAMPLE_CV)

    usage = AIUsageDaily.objects.get(company=company_a, function="match_job")
    rows = AIResult.objects.filter(company=company_a, function="match_job")
    assert usage.calls == 3 == rows.count()
    assert usage.input_tokens == sum(r.input_tokens for r in rows) == 3000
    assert usage.output_tokens == 1500
    assert usage.cost_inr == sum(r.cost_inr for r in rows) == Decimal("6.0000")  # 3 × (1 + 1)
    assert AIUsageDaily.objects.get(company=company_b, function="match_job").calls == 1


# ------------------------------------------------------------------ transport + isolation


def test_azure_request_format(company_a, azure_mode, monkeypatch):
    captured = {}

    class FakeResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout):
        captured.update(
            url=req.full_url,
            headers=dict(req.header_items()),
            body=json.loads(req.data),
            timeout=timeout,
        )
        body = {
            "choices": [{"message": {"content": good_match_json()}}],
            "usage": {"prompt_tokens": 321, "completion_tokens": 45},
        }
        return FakeResponse(json.dumps(body).encode())

    monkeypatch.setattr(service.urllib.request, "urlopen", urlopen)
    outcome = service.match_job(company_a, job=JOB, cv_text=SAMPLE_CV)
    assert captured["url"].startswith(
        "https://example-resource.openai.azure.com/openai/deployments/gpt-test/chat/completions?"
    )
    assert captured["headers"]["Api-key"] == "test-key"
    assert captured["body"]["temperature"] == 0
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert captured["timeout"] == azure_mode.AI_TIMEOUT_S
    assert outcome.result.model == "gpt-test"
    assert (outcome.result.input_tokens, outcome.result.output_tokens) == (321, 45)
    assert outcome.result.cost_inr > 0


def test_only_service_py_talks_to_azure_openai():
    root = Path(__file__).resolve().parents[3]  # backend/
    offenders = []
    for path in root.rglob("*.py"):
        if ".venv" in path.parts or "tests" in path.parts or path.name == "service.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "openai.azure.com" in text or "/chat/completions" in text or "import openai" in text:
            offenders.append(str(path.relative_to(root)))
    assert offenders == []


def test_embeddings_cached_and_similarity(company_a, company_b):
    sim_close = service.skill_similarity(company_a, "React", "ReactJS")
    sim_far = service.skill_similarity(company_a, "React", "Statistics")
    assert sim_close > sim_far
    count = SkillEmbedding.objects.filter(company=company_a).count()
    service.embed(company_a, ["react", "ReactJS"])  # all cached now
    assert SkillEmbedding.objects.filter(company=company_a).count() == count
    assert not SkillEmbedding.objects.filter(company=company_b).exists()
    assert AIUsageDaily.objects.get(company=company_a, function="embed").calls == 2
