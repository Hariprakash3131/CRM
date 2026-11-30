"""FAKE mode (AI_FAKE_MODE=true): deterministic, rule-based outputs with the same JSON shape as the
real model, computed from the same fairness-filtered inputs. Lets every team build and test
without Azure. Never used for real hiring decisions (results are stored with model "fake-ai-v1").
"""

from __future__ import annotations

import hashlib
import math
import re
from datetime import date
from typing import Any

MODEL = "fake-ai-v1"
EMBED_DIM = 64

ALIASES: dict[str, set[str]] = {
    "javascript": {"javascript", "js", "ecmascript"},
    "react": {"react", "reactjs", "react.js"},
    "rest apis": {"rest apis", "rest api", "restful"},
    "tailwind css": {"tailwind css", "tailwind", "tailwindcss"},
    "power bi": {"power bi", "powerbi"},
    "postgresql": {"postgresql", "postgres"},
    "node.js": {"node.js", "nodejs", "node"},
    "manual testing": {"manual testing", "test cases"},
}
SECTIONS = {"summary", "skills", "experience", "education", "projects"}
_EXP_LINE = re.compile(
    r"^(?P<company>.+?)\s+[-–]\s+(?P<title>.+?)\s*\((?P<start>[A-Za-z]{3,9}\.?\s+\d{4})\s*[-–]\s*"
    r"(?P<end>Present|Current|[A-Za-z]{3,9}\.?\s+\d{4})\)",
    re.IGNORECASE,
)
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_STOP = {
    "what",
    "with",
    "that",
    "this",
    "your",
    "have",
    "from",
    "they",
    "them",
    "when",
    "which",
    "would",
    "there",
    "their",
    "about",
    "into",
    "used",
    "using",
    "real",
    "explain",
    "give",
    "example",
    "project",
    "problems",
    "solve",
    "solved",
}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def skill_in_text(skill: str, text_norm: str) -> bool:
    key = norm(skill)
    for variant in ALIASES.get(key, set()) | {key}:
        if re.search(rf"(?<![\w]){re.escape(variant)}(?![\w])", text_norm):
            return True
    return False


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


# ---------------------------------------------------------------------------- CV parsing


def _sections(text: str) -> dict[str, list[str]]:
    current, out = "header", {"header": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        key = line.rstrip(":").lower()
        if key in SECTIONS:
            current = key
            out.setdefault(current, [])
            continue
        if ":" in line and line.split(":", 1)[0].strip().lower() in SECTIONS:
            label, rest = line.split(":", 1)
            out.setdefault(label.strip().lower(), []).append(rest.strip())
            continue
        out.setdefault(current, []).append(line)
    return out


def _ym(text: str) -> tuple[int, int] | None:
    m = re.match(r"([A-Za-z]{3})[A-Za-z]*\.?\s+(\d{4})", text.strip())
    if not m or m.group(1).lower() not in _MONTHS:
        return None
    return int(m.group(2)), _MONTHS[m.group(1).lower()]


def parse(text: str, today: tuple[int, int] | None = None) -> dict[str, Any]:
    if today is None:
        now = date.today()
        today = (now.year, now.month)
    sec = _sections(text)
    skills: list[str] = []
    for line in sec.get("skills", []):
        for part in re.split(r"[,;|•]", line):
            if part.strip() and part.strip() not in skills:
                skills.append(part.strip())
    experience, months = [], 0
    for line in sec.get("experience", []) + sec.get("header", []):
        m = _EXP_LINE.match(line)
        if not m:
            continue
        start, current = _ym(m["start"]), m["end"].lower() in ("present", "current")
        end = today if current else _ym(m["end"])
        if start and end:
            months += max(0, (end[0] - start[0]) * 12 + end[1] - start[1])
        experience.append(
            {
                "company": m["company"].strip(),
                "title": m["title"].strip(),
                "start": f"{start[0]}-{start[1]:02d}" if start else None,
                "end": None if current or not end else f"{end[0]}-{end[1]:02d}",
                "is_current": current,
            }
        )
    stated = re.search(r"(\d+)\s+years?(?:\s+(\d+)\s+months?)?", text, re.IGNORECASE)
    if stated:
        months = int(stated.group(1)) * 12 + int(stated.group(2) or 0)
    education = []
    for line in sec.get("education", []):
        year = re.findall(r"\b(19\d{2}|20\d{2})\b", line)
        education.append(
            {"degree": line.split(",")[0].strip(), "year": int(year[-1]) if year else None}
        )
    projects = []
    for line in sec.get("projects", []):
        title = line.split(":")[0].strip()
        tech = [s for s in skills if skill_in_text(s, norm(line))]
        projects.append({"title": title, "tech": tech})
    evidence = [
        ln
        for ln in (
            sec.get("skills", [])[:1] + sec.get("experience", [])[:1] + sec.get("education", [])[:1]
        )
        if ln
    ]
    return {
        "skills": skills,
        "experience": experience,
        "education": education,
        "projects": projects,
        "total_experience_months": min(months, 720),
        "reason": f"Found {len(skills)} skills, {len(experience)} jobs and "
        f"{len(education)} qualifications in the CV.",
        "evidence": evidence or [ln for ln in text.splitlines() if ln.strip()][:1],
    }


# ---------------------------------------------------------------------------- functions


def parse_resume(inputs: dict) -> dict:
    return parse(inputs["cv_text"])


def _source_line(text: str, needle_skill: str) -> str | None:
    for line in text.splitlines():
        if line.strip() and skill_in_text(needle_skill, norm(line)):
            return line.strip()
    return None


def match_job(inputs: dict) -> dict:
    job, profile, text = inputs["job"], inputs.get("profile") or {}, inputs["cv_text"]
    text_n = norm(text)
    parsed = parse(text)
    profile_skills = {norm(s) for s in profile.get("skills", []) if isinstance(s, str)}
    skills = job.get("skills") or []
    matched, req_total, req_hit, opt_total, opt_hit = [], 0, 0, 0, 0
    for s in skills:
        name, required = s["name"], bool(s.get("required", True))
        hit = skill_in_text(name, text_n) or norm(name) in profile_skills
        if hit:
            matched.append(name)
        if required:
            req_total, req_hit = req_total + 1, req_hit + hit
        else:
            opt_total, opt_hit = opt_total + 1, opt_hit + hit
    denom = 2 * req_total + opt_total
    skills_c = round(100 * (2 * req_hit + opt_hit) / denom) if denom else 100

    months = profile.get("total_experience_months")
    months = int(months) if isinstance(months, (int, float)) else parsed["total_experience_months"]
    min_exp = int(job.get("min_exp_months") or 0)
    exp_c = 100 if months >= min_exp else round(100 * months / min_exp) if min_exp else 100

    sec = _sections(text)
    project_lines = sec.get("projects", [])
    with_skill = [
        ln for ln in project_lines if any(skill_in_text(s["name"], norm(ln)) for s in skills)
    ]
    proj_c = (
        0 if not project_lines else 30 if not with_skill else 70 if len(with_skill) == 1 else 100
    )

    edu = " ".join(sec.get("education", [])).lower()
    qual = (job.get("qualification") or "").lower()
    if not edu:
        qual_c = 0
    elif "any" in qual or any(
        t.strip(" .") and t.strip(" .") in edu for t in re.split(r"[/,]| or ", qual)
    ):
        qual_c = 100
    else:
        qual_c = 60
    location = norm(job.get("location") or "")
    other_c = 100 if location and location in text_n else 60

    evidence: list[str] = []
    for name in matched:
        line = _source_line(text, name)
        if line and line not in evidence:
            evidence.append(line)
    for line in sec.get("experience", [])[:1]:
        if line not in evidence:
            evidence.append(line)
    evidence = evidence[:5] or [ln.strip() for ln in text.splitlines() if ln.strip()][:1]

    missing = [s["name"] for s in skills if s["name"] not in matched]
    reason = (
        f"Shows {len(matched)} of {len(skills)} job skills"
        + (f" (missing {', '.join(missing)})" if missing else "")
        + f"; about {months // 12} years {months % 12} months of experience against "
        f"{min_exp // 12} years {min_exp % 12} months required."
    )
    return {
        "components": {
            "skills": skills_c,
            "experience": exp_c,
            "projects": proj_c,
            "qualification": qual_c,
            "other": other_c,
        },
        "matched_skills": matched,
        "candidate_experience_months": months,
        "reason": reason,
        "evidence": evidence,
    }


def generate_questions(inputs: dict) -> dict:
    job, profile, text = inputs["job"], inputs.get("profile") or {}, inputs.get("cv_text", "")
    count = max(8, min(12, int(inputs.get("count") or 10)))
    skills = [s["name"] for s in job.get("skills") or []] or [job.get("title", "the role")]
    projects = [p["title"] for p in profile.get("projects", []) if p.get("title")]
    projects = projects or [p["title"] for p in parse(text)["projects"]] if text else projects
    questions = []
    i = 0
    while len(questions) < count:
        skill = skills[i % len(skills)]
        kind = i % 4
        if kind == 0:
            q = (
                f"How have you used {skill} in a real project, and what problem did it solve?",
                skill,
                "job",
                [
                    f"Concrete example using {skill}",
                    "The problem and the outcome",
                    "What they would do differently",
                ],
            )
        elif kind == 1:
            q = (
                f"What is a common mistake people make with {skill}, and how do you avoid it?",
                skill,
                "job",
                ["Names a real pitfall", "Explains why it happens", "Gives a fix"],
            )
        elif kind == 2 and projects:
            project = projects[(i // 4) % len(projects)]
            q = (
                f"Walk me through your project '{project}'. What was your role and what would "
                f"you improve?",
                "project",
                "cv",
                ["Clear personal role", "Technical decisions", "Honest improvement"],
            )
        else:
            q = (
                f"How would you debug a slow or failing feature built with {skill}?",
                "problem solving",
                "job",
                ["Reproduce first", "Measure / log", "Fix and verify"],
            )
        questions.append({"text": q[0], "topic": q[1], "source": q[2], "expected_points": q[3]})
        i += 1
    evidence = [f"Job skills: {', '.join(skills)}"] + (
        [f"CV project: {projects[0]}"] if projects else []
    )
    return {
        "questions": questions,
        "reason": f"{count} questions on the job's key skills and the candidate's own work.",
        "evidence": evidence,
    }


def _keywords(*texts: str) -> set[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z.+#]{3,}", " ".join(texts).lower())
    return {w for w in words if w not in _STOP}


def score_answer(inputs: dict) -> dict:
    answer = (inputs.get("answer") or "").strip()
    if not answer:
        dims = dict.fromkeys(
            ["technical", "problem_solving", "practical", "communication", "confidence"], 0
        )
        return {
            "score": 0,
            "dimensions": dims,
            "reason": "No answer was given to this question.",
            "evidence": ["No answer given"],
            "follow_up": "Could you try answering this " "question in your own words?",
        }
    keys = _keywords(inputs.get("question", ""), " ".join(inputs.get("expected_points") or []))
    words = re.findall(r"\w+", answer)
    hits = {k for k in keys if k in answer.lower()}
    coverage = len(hits) / len(keys) if keys else 0.5
    length = min(1.0, len(words) / 60)
    example = (
        1.0
        if re.search(r"\b(for example|in my project|we used|i built|i used)\b", answer, re.I)
        else 0.0
    )
    dims = {
        "technical": round(40 + 60 * coverage),
        "problem_solving": round(35 + 50 * coverage + 15 * length),
        "practical": round(30 + 50 * coverage + 20 * example),
        "communication": round(45 + 55 * length),
        "confidence": 75 if len(words) > 20 else 45,
    }
    weights = {
        "technical": 35,
        "problem_solving": 25,
        "practical": 20,
        "communication": 10,
        "confidence": 10,
    }
    score = round(sum(dims[k] * w for k, w in weights.items()) / 100, 2)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer) if len(s.strip()) > 3]
    evidence = [s for s in sentences if any(k in s.lower() for k in hits)][:2] or sentences[:1]
    return {
        "score": score,
        "dimensions": dims,
        "reason": f"Covers {len(hits)} of {len(keys)} expected ideas"
        + (" with a practical example." if example else "."),
        "evidence": evidence,
        "follow_up": (
            None if score >= 60 else "Can you give a concrete example from your own work for this?"
        ),
    }


SLOT_QUESTIONS = {
    "education": {
        "en": "What is your highest qualification?",
        "ta": "உங்கள் உயர்ந்த கல்வித் தகுதி என்ன?",
        "hi": "आपकी सबसे ऊँची शैक्षिक योग्यता क्या है?",
    },
    "experience": {
        "en": "How many years of work experience do you have?",
        "ta": "உங்களுக்கு எத்தனை ஆண்டு பணி அனுபவம் உள்ளது?",
        "hi": "आपके पास कितने साल का कार्य अनुभव है?",
    },
    "role": {
        "en": "Which role are you applying for?",
        "ta": "நீங்கள் எந்தப் பணிக்கு விண்ணப்பிக்கிறீர்கள்?",
        "hi": "आप किस पद के लिए आवेदन कर रहे हैं?",
    },
    "skills": {
        "en": "What are your main skills?",
        "ta": "உங்கள் முக்கியத் திறன்கள் என்ன?",
        "hi": "आपके मुख्य कौशल क्या हैं?",
    },
    "projects": {
        "en": "Tell me about one project you worked on.",
        "ta": "நீங்கள் செய்த ஒரு project பற்றிச் சொல்லுங்கள்.",
        "hi": "अपने किसी एक प्रोजेक्ट के बारे में बताइए।",
    },
    "expected_ctc": {
        "en": "What is your expected salary per year (CTC)?",
        "ta": "உங்கள் எதிர்பார்க்கும் ஆண்டு சம்பளம் (CTC) என்ன?",
        "hi": "आपकी अपेक्षित वार्षिक सैलरी (CTC) क्या है?",
    },
    "notice_period": {
        "en": "What is your notice period?",
        "ta": "உங்கள் notice period எவ்வளவு?",
        "hi": "आपका नोटिस पीरियड कितना है?",
    },
    "availability": {
        "en": "When are you available for an interview?",
        "ta": "நேர்காணலுக்கு நீங்கள் எப்போது வர முடியும்?",
        "hi": "आप इंटरव्यू के लिए कब उपलब्ध हैं?",
    },
    "cv": {
        "en": "Please upload your CV.",
        "ta": "உங்கள் CV-ஐப் பதிவேற்றவும்.",
        "hi": "कृपया अपना CV अपलोड करें।",
    },
}
_TEXT = {
    "greeting": {
        "en": "Hello! I can help you apply.",
        "ta": "வணக்கம்! விண்ணப்பிக்க உதவுகிறேன்.",
        "hi": "नमस्ते! मैं आवेदन में आपकी मदद कर सकता हूँ।",
    },
    "thanks": {"en": "Thank you.", "ta": "நன்றி.", "hi": "धन्यवाद।"},
    "handover": {
        "en": "I will ask a recruiter to help you with this.",
        "ta": "இதற்கு ஒரு recruiter உங்களுக்கு உதவுவார்.",
        "hi": "इसमें एक रिक्रूटर आपकी मदद करेंगे।",
    },
    "status": {
        "en": "A recruiter will share your application status soon.",
        "ta": "உங்கள் விண்ணப்ப நிலையை recruiter விரைவில் தெரிவிப்பார்.",
        "hi": "आपके आवेदन की स्थिति रिक्रूटर जल्द बताएंगे।",
    },
    "booking": {
        "en": "Let me check the interview slots for you.",
        "ta": "உங்களுக்கான நேர்காணல் நேரங்களைப் பார்க்கிறேன்.",
        "hi": "मैं आपके लिए इंटरव्यू स्लॉट देखता हूँ।",
    },
    "done": {
        "en": "I have all your details. We will be in touch.",
        "ta": "உங்கள் விவரங்கள் அனைத்தும் கிடைத்தன. விரைவில் தொடர்பு கொள்வோம்.",
        "hi": "आपकी सारी जानकारी मिल गई है। हम जल्द संपर्क करेंगे।",
    },
}


def chat_reply(inputs: dict) -> dict:
    lang = inputs.get("language") if inputs.get("language") in ("en", "ta", "hi") else "en"
    message = (inputs.get("message") or "").strip()
    next_slot = inputs.get("next_slot") or ""
    low = message.lower()
    ask = SLOT_QUESTIONS.get(next_slot, {}).get(lang, "")
    if re.fullmatch(r"(hi|hello|hey|vanakkam|namaste|வணக்கம்|नमस्ते)[!. ]*", low):
        return {
            "reply": f"{_TEXT['greeting'][lang]} {ask}".strip(),
            "intent": "greeting",
            "confidence": 0.95,
            "extracted": {},
            "handover": False,
            "reason": "Greeting; asked for the next detail.",
        }
    if re.search(r"\b(book|slot|reschedule)\b|interview time|நேரம்|स्लॉट", low):
        return {
            "reply": _TEXT["booking"][lang],
            "intent": "slot_booking",
            "confidence": 0.85,
            "extracted": {},
            "handover": False,
            "reason": "Asked to book an interview slot.",
        }
    if re.search(r"status|நிலை|स्थिति", low):
        return {
            "reply": _TEXT["status"][lang],
            "intent": "status_check",
            "confidence": 0.8,
            "extracted": {},
            "handover": False,
            "reason": "Asked about application status.",
        }
    if message.endswith("?") or not next_slot:
        return {
            "reply": _TEXT["handover"][lang],
            "intent": "question",
            "confidence": 0.3,
            "extracted": {},
            "handover": True,
            "reason": "Question the assistant cannot answer reliably.",
        }
    following = inputs.get("following_slot") or ""
    then = SLOT_QUESTIONS.get(following, {}).get(lang, _TEXT["done"][lang])
    return {
        "reply": f"{_TEXT['thanks'][lang]} {then}",
        "intent": "provide_detail",
        "confidence": 0.9,
        "extracted": {next_slot: message},
        "handover": False,
        "reason": f"Stored the candidate's answer for {next_slot}.",
    }


def hire_confidence(inputs: dict) -> dict:
    summary = inputs.get("summary") or {}
    labels = {
        "screening_score": "Screening match",
        "aptitude_percent": "Aptitude test",
        "round1_score": "Round 1 (AI interview)",
        "round2_percent": "Round 2",
        "integrity_score": "Integrity score",
    }
    scores = {k: float(summary[k]) for k in labels if isinstance(summary.get(k), (int, float))}
    base = sum(scores.values()) / len(scores) if scores else 50.0
    risks, strengths = [], []
    if summary.get("integrity_review") == "pending":
        base -= 5
        risks.append("Proctoring flags still waiting for recruiter review.")
    for key, value in scores.items():
        if value >= 75:
            strengths.append(f"Strong {labels[key].lower()} ({value:g}).")
        elif value < 60:
            risks.append(f"Low {labels[key].lower()} ({value:g}).")
    score = round(max(0.0, min(100.0, base)), 2)
    rec = (
        "strong_hire"
        if score >= 85
        else "hire" if score >= 70 else "borderline" if score >= 55 else "no_hire"
    )
    evidence = [f"{labels[k]}: {v:g}" for k, v in scores.items()] or ["No round results yet"]
    return {
        "score": score,
        "recommendation": rec,
        "strengths": strengths[:4],
        "risks": risks[:4] or ["No major risks in the round results."],
        "reason": f"Average of {len(scores)} round results"
        + (
            " with an open integrity review."
            if summary.get("integrity_review") == "pending"
            else "."
        ),
        "evidence": evidence,
    }


def evaluate_round2(inputs: dict) -> dict:
    tasks = inputs.get("tasks") or []
    strengths, risks, evidence = [], [], []
    for t in tasks:
        pct = 100 * float(t.get("score") or 0) / float(t.get("max_score") or 100)
        label = f"{t.get('title', 'Task')} ({t.get('kind', 'coding')})"
        if t.get("tests_total"):
            label += f": {t.get('tests_passed', 0)}/{t['tests_total']} test cases"
        (strengths if pct >= 60 else risks).append(f"{label}, {pct:.0f}%")
        lines = [ln.strip() for ln in str(t.get("submission") or "").splitlines() if ln.strip()]
        if lines and len(evidence) < 5:
            evidence.append(max(lines[:30], key=len)[:200])
    if not evidence:
        evidence = ["No code or answer was submitted."]
    done = sum(1 for t in tasks if t.get("submission"))
    return {
        "summary": f"Completed {done} of {len(tasks)} tasks. "
        + ("Strong on: " + "; ".join(strengths) + ". " if strengths else "")
        + ("Needs review: " + "; ".join(risks) + "." if risks else ""),
        "strengths": strengths,
        "risks": risks,
        "reason": "Evaluation based on the automatic test results and the submitted work.",
        "evidence": evidence,
    }


FUNCTIONS = {
    "parse_resume": parse_resume,
    "match_job": match_job,
    "generate_questions": generate_questions,
    "score_answer": score_answer,
    "chat_reply": chat_reply,
    "hire_confidence": hire_confidence,
    "evaluate_round2": evaluate_round2,
}


def run(function: str, inputs: dict) -> dict:
    return FUNCTIONS[function](inputs)


def embed(text: str) -> list[float]:
    """Character-trigram hashing: similar spellings (React / ReactJS) get similar vectors."""
    vec = [0.0] * EMBED_DIM
    t = f"  {norm(text)}  "
    for i in range(len(t) - 2):
        h = int(hashlib.md5(t[i : i + 3].encode()).hexdigest(), 16)  # noqa: S324 - not security
        vec[h % EMBED_DIM] += 1.0 if (h >> 8) % 2 else -1.0
    length = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / length, 6) for v in vec]
