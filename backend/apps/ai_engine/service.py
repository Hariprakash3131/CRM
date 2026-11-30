"""The shared AI service — the ONLY module that calls Azure OpenAI (CLAUDE.md rule 3, brief §7.1).

Every public function:
  1. passes all inputs through the fairness filter (fairness.py) before a prompt is built,
  2. builds the prompt from a versioned file (prompts/<function>/<version>.md),
  3. calls Azure OpenAI (or the deterministic FAKE engine when AI_FAKE_MODE is on),
  4. validates the JSON against a schema + domain checks (evidence must be quoted from the
     source text; scores need a reason and evidence) and retries ONCE if it is invalid,
  5. saves an ai_results row (score, reason, evidence, model, prompt version, tokens, cost, time)
     and adds tokens/cost to ai_usage_daily for the company.

Server-side maths: for match_job the model only rates components; the weighted score, missing
skills and experience gap are computed here, so the numbers are always explainable.
"""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from string import Template
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.ai_engine import fairness, fake
from apps.ai_engine.models import AIResult, AIResultStatus, AIUsageDaily, SkillEmbedding
from apps.ai_engine.schemas import SCHEMAS, SCORING_FUNCTIONS, validate

PROMPT_DIR = Path(__file__).parent / "prompts"
PROMPT_VERSIONS = {
    "parse_resume": "v1",
    "match_job": "v1",
    "generate_questions": "v1",
    "score_answer": "v1",
    "chat_reply": "v1",
    "hire_confidence": "v1",
    "evaluate_round2": "v1",
}
COMPONENTS = ["skills", "experience", "projects", "qualification", "other"]


class AIError(Exception):
    """Base class. `result` is the ai_results row written for the failed call."""

    def __init__(self, message: str, result: AIResult | None = None):
        super().__init__(message)
        self.result = result


class AIServiceError(AIError):
    """Azure unreachable / timeout / HTTP error after one retry."""


class AIInvalidOutput(AIError):
    """The model's JSON was invalid twice (schema, missing reason/evidence, invented evidence)."""


@dataclass
class AIOutcome:
    data: dict[str, Any]
    result: AIResult


# ============================================================================ prompts


def load_prompt(function: str) -> tuple[str, str, str]:
    version = PROMPT_VERSIONS[function]
    text = (PROMPT_DIR / function / f"{version}.md").read_text(encoding="utf-8")
    _, rest = text.split("## system", 1)
    system, user = rest.split("## user", 1)
    return system.strip(), user.strip(), f"{function}/{version}"


def build_messages(function: str, variables: dict[str, Any]) -> list[dict[str, str]]:
    """Variables must already be fairness-filtered (the public functions do this)."""
    system, user, _ = load_prompt(function)
    values = {
        k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        for k, v in variables.items()
    }
    return [
        {"role": "system", "content": Template(system).safe_substitute(values)},
        {"role": "user", "content": Template(user).substitute(values)},
    ]


# ============================================================================ transport (Azure)


def _azure_post(path: str, payload: dict) -> dict:
    endpoint = settings.AZURE_OPENAI_ENDPOINT.rstrip("/")
    if not endpoint or not settings.AZURE_OPENAI_API_KEY:
        raise AIServiceError("Azure OpenAI is not configured (set AI_FAKE_MODE=true for dev).")
    url = f"{endpoint}/openai/deployments/{path}?api-version={settings.AZURE_OPENAI_API_VERSION}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "api-key": settings.AZURE_OPENAI_API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.AI_TIMEOUT_S) as resp:  # noqa: S310
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise AIServiceError(f"Azure OpenAI HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIServiceError(f"Azure OpenAI unreachable: {exc}") from exc


def _send(messages: list[dict[str, str]]) -> tuple[str, int, int]:
    """Chat completion in JSON mode. Returns (content, input_tokens, output_tokens)."""
    data = _azure_post(
        f"{settings.AZURE_OPENAI_DEPLOYMENT}/chat/completions",
        {
            "messages": messages,
            "temperature": 0,
            "max_tokens": settings.AI_MAX_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
        },
    )
    usage = data.get("usage") or {}
    content = data["choices"][0]["message"]["content"] or ""
    return content, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def _send_embeddings(texts: list[str]) -> tuple[list[list[float]], int]:
    data = _azure_post(f"{settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT}/embeddings", {"input": texts})
    vectors = [item["embedding"] for item in sorted(data["data"], key=lambda d: d["index"])]
    return vectors, int((data.get("usage") or {}).get("prompt_tokens", 0))


# ============================================================================ bookkeeping


def _cost(tokens_in: int, tokens_out: int, *, embedding: bool = False) -> Decimal:
    if settings.AI_FAKE_MODE:
        return Decimal("0")
    if embedding:
        return Decimal(settings.AI_PRICE_INR_PER_1K_EMBEDDING) * tokens_in / 1000
    return (
        Decimal(settings.AI_PRICE_INR_PER_1K_INPUT) * tokens_in
        + Decimal(settings.AI_PRICE_INR_PER_1K_OUTPUT) * tokens_out
    ) / 1000


def _model_name(embedding: bool = False) -> str:
    if settings.AI_FAKE_MODE:
        return fake.MODEL
    return (
        settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT
        if embedding
        else settings.AZURE_OPENAI_DEPLOYMENT
    )


def _add_usage(company, function: str, tokens_in: int, tokens_out: int, cost: Decimal) -> None:
    company_id = getattr(company, "pk", company)
    today = timezone.localdate()
    AIUsageDaily.objects.get_or_create(company_id=company_id, date=today, function=function)
    AIUsageDaily.objects.filter(company_id=company_id, date=today, function=function).update(
        calls=F("calls") + 1,
        input_tokens=F("input_tokens") + tokens_in,
        output_tokens=F("output_tokens") + tokens_out,
        cost_inr=F("cost_inr") + cost,
    )


def _save(
    company, function, obj, *, status, data, version, tokens_in, tokens_out, latency_ms, error=""
) -> AIResult:
    score = data.get("score") if isinstance(data, dict) else None
    cost = _cost(tokens_in, tokens_out)
    with transaction.atomic():
        result = AIResult.objects.create(
            company_id=getattr(company, "pk", company),
            function=function,
            object_type=obj._meta.model_name if obj is not None else "",
            object_id=getattr(obj, "pk", None),
            score=(
                Decimal(str(score)).quantize(Decimal("0.01"), ROUND_HALF_UP)
                if isinstance(score, (int, float))
                else None
            ),
            reason=(data or {}).get("reason", "") if isinstance(data, dict) else "",
            evidence=(data or {}).get("evidence", []) if isinstance(data, dict) else [],
            output=data if isinstance(data, dict) else {},
            model=_model_name(),
            prompt_version=version,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            cost_inr=cost,
            latency_ms=latency_ms,
            status=status,
            error=error[:2000],
        )
        _add_usage(company, function, tokens_in, tokens_out, cost)
    return result


# ============================================================================ runner


def _normalise_line(text: str) -> str:
    return " ".join(text.split()).lower()


def quoted_from(source: str) -> Callable[[list[str]], str | None]:
    """Domain check: every evidence item must be copied from `source` (anti-hallucination)."""
    haystack = _normalise_line(source)

    def check(evidence: list[str]) -> str | None:
        missing = [e for e in evidence if _normalise_line(e) not in haystack]
        if missing:
            return f"evidence must be copied exactly from the source text; not found: {missing[:2]}"
        return None

    return check


def _validate(function: str, content: str, check) -> tuple[dict | None, str | None]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return None, "the reply was not valid JSON"
    if not isinstance(data, dict):
        return None, "the reply must be a JSON object"
    errors = validate(SCHEMAS[function], data)
    if errors:
        return data, "; ".join(errors[:5])
    if function in SCORING_FUNCTIONS and (
        not str(data.get("reason", "")).strip() or not data.get("evidence")
    ):
        return data, "a score needs a reason and evidence"
    if check:
        problem = check(data)
        if problem:
            return data, problem
    return data, None


def _run(
    company,
    function: str,
    variables: dict[str, Any],
    *,
    fake_inputs: dict[str, Any],
    obj=None,
    check: Callable[[dict], str | None] | None = None,
    finalize: Callable[[dict], dict] | None = None,
) -> AIOutcome:
    messages = build_messages(function, variables)
    _, _, version = load_prompt(function)
    tokens_in = tokens_out = 0
    started = time.monotonic()
    problem, last_data, failure = "", None, AIInvalidOutput
    for _attempt in range(2):  # first try + one retry
        try:
            if settings.AI_FAKE_MODE:
                content = json.dumps(fake.run(function, fake_inputs), ensure_ascii=False)
                t_in = sum(fake.estimate_tokens(m["content"]) for m in messages)
                t_out = fake.estimate_tokens(content)
            else:
                content, t_in, t_out = _send(messages)
        except AIServiceError as exc:
            problem, failure = str(exc), AIServiceError
            continue
        tokens_in, tokens_out = tokens_in + t_in, tokens_out + t_out
        data, problem = _validate(function, content, check)
        last_data, failure = data, AIInvalidOutput
        if problem is None:
            if finalize:
                data = finalize(data)
            result = _save(
                company,
                function,
                obj,
                status=AIResultStatus.OK,
                data=data,
                version=version,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
            return AIOutcome(data=data, result=result)
        messages = messages + [
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": f"Your reply was rejected: {problem}. Reply again with "
                "one valid JSON object that follows every rule.",
            },
        ]
    status = AIResultStatus.ERROR if failure is AIServiceError else AIResultStatus.INVALID
    result = _save(
        company,
        function,
        obj,
        status=status,
        data=last_data or {},
        version=version,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=int((time.monotonic() - started) * 1000),
        error=problem,
    )
    raise failure(f"{function} failed after retry: {problem}", result)


# ============================================================================ inputs


def job_payload(job) -> dict[str, Any]:
    """Job facts the AI may see. Salary is left out: it must not influence the match."""
    if isinstance(job, dict):
        source = job
    else:
        source = {
            "title": job.title,
            "description": job.description,
            "skills": job.skills,
            "min_exp_months": job.min_exp_months,
            "max_exp_months": job.max_exp_months,
            "qualification": job.qualification,
            "location": job.location,
            "work_mode": job.work_mode,
        }
    allowed = {
        "title",
        "description",
        "skills",
        "min_exp_months",
        "max_exp_months",
        "qualification",
        "location",
        "work_mode",
    }
    return fairness.clean_dict({k: v for k, v in source.items() if k in allowed})


def _company_weights(company, job) -> dict[str, int]:
    from apps.platform.services.company_settings import get_setting

    if not isinstance(job, dict) and job.screening_weights:
        return job.screening_weights
    return get_setting(company, "screening.weights")


# ============================================================================ public API


def parse_resume(
    company, *, cv_text: str, blind: bool = False, candidate_name: str = "", obj=None
) -> AIOutcome:
    """CV text -> structured profile (skills, experience, education, projects, total months)."""
    text = fairness.clean_text(
        cv_text, blind=blind, names=[candidate_name] if candidate_name else []
    )
    evidence_ok = quoted_from(text)
    return _run(
        company,
        "parse_resume",
        {"cv_text": text},
        fake_inputs={"cv_text": text},
        obj=obj,
        check=lambda d: evidence_ok(d["evidence"]),
    )


def match_job(
    company,
    *,
    job,
    cv_text: str,
    profile: dict | None = None,
    weights: dict | None = None,
    blind: bool = False,
    candidate_name: str = "",
    obj=None,
) -> AIOutcome:
    """Match % of a CV against a job, with matched/missing skills, experience gap, evidence lines.

    Returns data: score, breakdown (weighted points), components (0-100), weights,
    matched_skills, missing_skills, candidate_experience_months, experience_gap_months,
    reason, evidence (exact CV lines).
    """
    names = [candidate_name] if candidate_name else []
    job_info = job_payload(job)
    text = fairness.clean_text(cv_text, blind=blind, names=names)
    profile_clean = fairness.clean_dict(profile, blind=blind, names=names)
    weights = weights or _company_weights(company, job)
    job_skills = [s["name"] for s in job_info.get("skills") or []]
    skill_keys = {fake.norm(s) for s in job_skills}
    evidence_ok = quoted_from(text)

    def check(data: dict) -> str | None:
        unknown = [s for s in data["matched_skills"] if fake.norm(s) not in skill_keys]
        if unknown:
            return f"matched_skills must come from the job's skill list; unknown: {unknown[:3]}"
        return evidence_ok(data["evidence"])

    def finalize(data: dict) -> dict:
        comps = {k: float(data["components"][k]) for k in COMPONENTS}
        total_w = sum(weights.get(k, 0) for k in COMPONENTS) or 100
        breakdown = {k: round(comps[k] * weights.get(k, 0) / total_w, 2) for k in COMPONENTS}
        matched_keys = {fake.norm(s) for s in data["matched_skills"]}
        months = data["candidate_experience_months"]
        return {
            "score": round(sum(breakdown.values()), 2),
            "breakdown": breakdown,
            "components": comps,
            "weights": weights,
            "matched_skills": [s for s in job_skills if fake.norm(s) in matched_keys],
            "missing_skills": [s for s in job_skills if fake.norm(s) not in matched_keys],
            "candidate_experience_months": months,
            "experience_gap_months": max(0, int(job_info.get("min_exp_months") or 0) - months),
            "reason": data["reason"],
            "evidence": data["evidence"],
        }

    variables = {
        "job_json": job_info,
        "weights_json": weights,
        "profile_json": profile_clean,
        "cv_text": text,
    }
    return _run(
        company,
        "match_job",
        variables,
        fake_inputs={"job": job_info, "profile": profile_clean, "cv_text": text},
        obj=obj,
        check=check,
        finalize=finalize,
    )


def generate_questions(
    company, *, job, profile: dict | None = None, cv_text: str = "", count: int = 10, obj=None
) -> AIOutcome:
    """8–12 Round 1 questions from the job and the candidate's CV (brief §6.3)."""
    count = max(8, min(12, count))
    job_info = job_payload(job)
    profile_clean = fairness.clean_dict(profile)
    text = fairness.clean_text(cv_text)
    variables = {
        "job_json": job_info,
        "profile_json": profile_clean,
        "cv_text": text,
        "count": str(count),
    }
    return _run(
        company,
        "generate_questions",
        variables,
        fake_inputs={"job": job_info, "profile": profile_clean, "cv_text": text, "count": count},
        obj=obj,
    )


def score_answer(
    company,
    *,
    question: str,
    answer: str,
    job_title: str = "",
    expected_points: list[str] | None = None,
    obj=None,
) -> AIOutcome:
    """Score one transcript answer 0–100 with five dimensions, evidence quoted from the answer."""
    clean_answer = fairness.clean_text(answer)
    evidence_ok = quoted_from(clean_answer)

    def check(data: dict) -> str | None:
        return evidence_ok(data["evidence"]) if clean_answer.strip() else None

    variables = {
        "job_title": job_title or "the role",
        "question": question,
        "expected_points_json": expected_points or [],
        "answer": clean_answer,
    }
    return _run(
        company,
        "score_answer",
        variables,
        fake_inputs={
            "question": question,
            "expected_points": expected_points or [],
            "answer": clean_answer,
        },
        obj=obj,
        check=check,
    )


def chat_reply(
    company,
    *,
    message: str,
    language: str = "en",
    slots: dict | None = None,
    next_slot: str = "",
    following_slot: str = "",
    history: list | None = None,
    obj=None,
) -> AIOutcome:
    """Chatbot answer (web + WhatsApp share this). Low confidence -> handover to a recruiter."""
    clean_message = fairness.clean_text(message)
    clean_slots = fairness.clean_dict(slots)
    clean_history = fairness.clean_value(history or [])
    variables = {
        "company": getattr(company, "name", "our company"),
        "language": language,
        "slots_json": clean_slots,
        "next_slot": next_slot or "none",
        "history_json": clean_history[-10:],
        "message": clean_message,
    }
    outcome = _run(
        company,
        "chat_reply",
        variables,
        fake_inputs={
            "message": clean_message,
            "language": language,
            "slots": clean_slots,
            "next_slot": next_slot,
            "following_slot": following_slot,
        },
        obj=obj,
    )
    if outcome.data["confidence"] < settings.AI_CHAT_HANDOVER_BELOW:
        outcome.data["handover"] = True
    return outcome


def evaluate_round2(company, *, job_title: str, tasks: list[dict], obj=None) -> AIOutcome:
    """Written evaluation of a Round 2 test (scores come from test cases; this explains them).
    tasks: [{title, kind, score, max_score, tests_passed, tests_total, submission}]"""
    clean = fairness.clean_value(tasks)
    source = "\n".join(str(t.get("submission") or "") for t in clean)
    evidence_ok = quoted_from(source)
    return _run(
        company,
        "evaluate_round2",
        {
            "company": getattr(company, "name", "the company"),
            "job_title": job_title or "the role",
            "tasks_json": clean,
        },
        fake_inputs={"tasks": clean},
        obj=obj,
        check=lambda d: evidence_ok(d["evidence"]) if source.strip() else None,
    )


def hire_confidence(company, *, job, summary: dict, obj=None) -> AIOutcome:
    """One combined view of all rounds for HR (brief: Hire Confidence report)."""
    job_info = job_payload(job)
    clean_summary = fairness.clean_dict(summary, blind=True)
    variables = {"job_json": job_info, "summary_json": clean_summary}
    return _run(
        company,
        "hire_confidence",
        variables,
        fake_inputs={"job": job_info, "summary": clean_summary},
        obj=obj,
    )


# ============================================================================ embeddings


def embed(company, texts: list[str]) -> list[list[float]]:
    """Vectors for skill names, cached per company and model in skill_embeddings."""
    model = _model_name(embedding=True)
    keys = [fake.norm(t) for t in texts]
    cached = {
        e.skill_norm: e.vector
        for e in SkillEmbedding.objects.filter(
            company_id=getattr(company, "pk", company), model=model, skill_norm__in=set(keys)
        )
    }
    todo = sorted({k for k in keys if k not in cached})
    if todo:
        started = time.monotonic()
        if settings.AI_FAKE_MODE:
            vectors, tokens = [fake.embed(t) for t in todo], sum(map(fake.estimate_tokens, todo))
        else:
            vectors, tokens = _send_embeddings(todo)
        for key, vector in zip(todo, vectors, strict=True):
            SkillEmbedding.objects.get_or_create(
                company_id=getattr(company, "pk", company),
                skill_norm=key,
                model=model,
                defaults={"vector": vector},
            )
            cached[key] = vector
        cost = _cost(tokens, 0, embedding=True)
        AIResult.objects.create(
            company_id=getattr(company, "pk", company),
            function="embed",
            model=model,
            prompt_version="embed/v1",
            input_tokens=tokens,
            cost_inr=cost,
            latency_ms=int((time.monotonic() - started) * 1000),
            reason=f"Embedded {len(todo)} new skill names.",
            evidence=todo[:20],
        )
        _add_usage(company, "embed", tokens, 0, cost)
    return [cached[k] for k in keys]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def skill_similarity(company, a: str, b: str) -> float:
    va, vb = embed(company, [a, b])
    return round(cosine(va, vb), 4)
