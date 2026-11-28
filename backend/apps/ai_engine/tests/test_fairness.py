"""Protected facts never reach a prompt (CLAUDE.md rule 3: "Test this")."""

import json

import pytest

from apps.ai_engine import fairness, service

from .conftest import JOB, PROTECTED_VALUES, SAMPLE_CV


def test_clean_text_removes_protected_lines_and_contacts():
    out = fairness.clean_text(SAMPLE_CV)
    for value in PROTECTED_VALUES:
        assert value not in out
    assert "Python, Django, REST APIs" in out  # job facts kept
    assert "(Jul 2023 - Present)" in out  # dates are not mistaken for phone numbers
    assert "[email]" in out and "[phone]" in out


def test_inline_protected_values_removed():
    text = "Location: Pune | Age: 29 | Gender: Male | Religion: X-faith | 31 years old"
    out = fairness.clean_text(text)
    assert "29" not in out and "Male" not in out and "X-faith" not in out
    assert "Pune" in out


def test_blind_mode_hides_name_and_college():
    out = fairness.clean_text(SAMPLE_CV, blind=True, names=["Asha Raman"])
    assert "Asha" not in out and "Raman" not in out
    assert "Coastal Institute" not in out and "[institution]" in out
    normal = fairness.clean_text(SAMPLE_CV, names=["Asha Raman"])
    assert "Asha Raman" in normal and "Coastal Institute" in normal


def test_clean_dict_drops_protected_keys_recursively():
    data = {
        "full_name": "Asha Raman",
        "gender": "female",
        "date_of_birth": "1996-03-14",
        "religion": "x",
        "caste": "y",
        "marital_status": "married",
        "photo_path": "p.jpg",
        "age": 30,
        "email": "a@b.test",
        "skills": ["Python"],
        "family": {"candidate_gender": "female", "note": "Gender: Female"},
        "education": [{"degree": "B.E", "college": "Coastal Institute (fictional)"}],
    }
    out = fairness.clean_dict(data)
    flat = json.dumps(out).lower()
    for word in [
        "gender",
        "1996",
        "religion",
        "caste",
        "married",
        "p.jpg",
        "a@b.test",
        "female",
        '"age"',
    ]:
        assert word not in flat, word
    assert out["skills"] == ["Python"] and out["full_name"] == "Asha Raman"
    blind = fairness.clean_dict(data, blind=True)
    assert "full_name" not in blind and "college" not in blind["education"][0]


@pytest.mark.django_db
@pytest.mark.parametrize("blind", [False, True])
def test_protected_fields_never_reach_any_prompt(company_a, capture_prompts, blind):
    profile = {
        "gender": "Female",
        "religion": "Example-religion",
        "caste": "Example-caste",
        "date_of_birth": "14-03-1996",
        "age": 30,
        "marital_status": "Married",
        "photo": "asha.jpg",
        "skills": ["Python"],
        "total_experience_months": 40,
    }
    service.match_job(
        company_a,
        job=JOB,
        cv_text=SAMPLE_CV,
        profile=profile,
        blind=blind,
        candidate_name="Asha Raman",
    )
    service.parse_resume(company_a, cv_text=SAMPLE_CV, blind=blind, candidate_name="Asha Raman")
    service.generate_questions(company_a, job=JOB, profile=profile, cv_text=SAMPLE_CV)
    service.score_answer(
        company_a,
        question="Explain Django ORM.",
        answer="I am 29 years old. Gender: Female. Django ORM maps models.",
    )
    service.chat_reply(
        company_a,
        message="My religion: Example-religion",
        next_slot="skills",
        slots={"caste": "Example-caste", "skills": "Python"},
    )
    service.hire_confidence(
        company_a, job=JOB, summary={"gender": "Female", "full_name": "Asha", "round1_score": 70}
    )
    assert len(capture_prompts) == 6
    for messages in capture_prompts:
        prompt = "\n".join(m["content"] for m in messages)
        for value in PROTECTED_VALUES:
            assert value not in prompt, value
        assert "29 years old" not in prompt
    if blind:
        first_two = "\n".join(m["content"] for msgs in capture_prompts[:2] for m in msgs)
        assert "Asha" not in first_two and "Coastal Institute" not in first_two
