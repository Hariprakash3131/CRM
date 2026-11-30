"""JSON schemas for every AI function + a small validator (subset of JSON Schema: type, required,
properties, items, enum, minimum, maximum, minItems, maxItems, minLength). No extra library."""

from __future__ import annotations

from typing import Any

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES[name])


def validate(schema: dict, value: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    expected = schema.get("type")
    if expected:
        names = expected if isinstance(expected, list) else [expected]
        if not any(_is_type(value, n) for n in names):
            return [f"{path}: expected {'/'.join(names)}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: must be one of {schema['enum']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above {schema['maximum']}")
    if isinstance(value, str) and len(value.strip()) < schema.get("minLength", 0):
        errors.append(f"{path}: too short")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: needs at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: at most {schema['maxItems']} items")
        if "items" in schema:
            for i, item in enumerate(value):
                errors += validate(schema["items"], item, f"{path}[{i}]")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key}: required")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                errors += validate(sub, value[key], f"{path}.{key}")
    return errors


STR = {"type": "string"}
STR_LIST = {"type": "array", "items": STR}
PERCENT = {"type": "number", "minimum": 0, "maximum": 100}
REASON = {"type": "string", "minLength": 10}
EVIDENCE = {"type": "array", "items": {"type": "string", "minLength": 3}, "minItems": 1}

SCHEMAS: dict[str, dict] = {
    "parse_resume": {
        "type": "object",
        "required": [
            "skills",
            "experience",
            "education",
            "projects",
            "total_experience_months",
            "reason",
            "evidence",
        ],
        "properties": {
            "skills": STR_LIST,
            "experience": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["company", "title"],
                    "properties": {
                        "company": STR,
                        "title": STR,
                        "start": {"type": ["string", "null"]},
                        "end": {"type": ["string", "null"]},
                        "is_current": {"type": "boolean"},
                    },
                },
            },
            "education": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["degree"],
                    "properties": {"degree": STR, "year": {"type": ["integer", "null"]}},
                },
            },
            "projects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["title"],
                    "properties": {"title": STR, "tech": STR_LIST},
                },
            },
            "total_experience_months": {"type": "integer", "minimum": 0, "maximum": 720},
            "reason": REASON,
            "evidence": EVIDENCE,
        },
    },
    "match_job": {
        "type": "object",
        "required": [
            "components",
            "matched_skills",
            "candidate_experience_months",
            "reason",
            "evidence",
        ],
        "properties": {
            "components": {
                "type": "object",
                "required": ["skills", "experience", "projects", "qualification", "other"],
                "properties": {
                    k: PERCENT
                    for k in ["skills", "experience", "projects", "qualification", "other"]
                },
            },
            "matched_skills": STR_LIST,
            "candidate_experience_months": {"type": "integer", "minimum": 0, "maximum": 720},
            "reason": REASON,
            "evidence": EVIDENCE,
        },
    },
    "generate_questions": {
        "type": "object",
        "required": ["questions", "reason", "evidence"],
        "properties": {
            "questions": {
                "type": "array",
                "minItems": 8,
                "maxItems": 12,
                "items": {
                    "type": "object",
                    "required": ["text", "topic", "source", "expected_points"],
                    "properties": {
                        "text": {"type": "string", "minLength": 10},
                        "topic": STR,
                        "source": {"type": "string", "enum": ["job", "cv"]},
                        "expected_points": STR_LIST,
                    },
                },
            },
            "reason": REASON,
            "evidence": EVIDENCE,
        },
    },
    "score_answer": {
        "type": "object",
        "required": ["score", "dimensions", "reason", "evidence", "follow_up"],
        "properties": {
            "score": PERCENT,
            "dimensions": {
                "type": "object",
                "required": [
                    "technical",
                    "problem_solving",
                    "practical",
                    "communication",
                    "confidence",
                ],
                "properties": {
                    k: PERCENT
                    for k in [
                        "technical",
                        "problem_solving",
                        "practical",
                        "communication",
                        "confidence",
                    ]
                },
            },
            "reason": REASON,
            "evidence": EVIDENCE,
            "follow_up": {"type": ["string", "null"]},
        },
    },
    "chat_reply": {
        "type": "object",
        "required": ["reply", "intent", "confidence", "extracted", "handover", "reason"],
        "properties": {
            "reply": {"type": "string", "minLength": 1},
            "intent": STR,
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "extracted": {"type": "object"},
            "handover": {"type": "boolean"},
            "reason": {"type": "string", "minLength": 3},
        },
    },
    "evaluate_round2": {
        "type": "object",
        "required": ["summary", "strengths", "risks", "reason", "evidence"],
        "properties": {
            "summary": {"type": "string", "minLength": 10},
            "strengths": STR_LIST,
            "risks": STR_LIST,
            "reason": REASON,
            "evidence": EVIDENCE,
        },
    },
    "hire_confidence": {
        "type": "object",
        "required": ["score", "recommendation", "strengths", "risks", "reason", "evidence"],
        "properties": {
            "score": PERCENT,
            "recommendation": {
                "type": "string",
                "enum": ["strong_hire", "hire", "borderline", "no_hire"],
            },
            "strengths": STR_LIST,
            "risks": STR_LIST,
            "reason": REASON,
            "evidence": EVIDENCE,
        },
    },
}

# Functions whose result is a score: reason and evidence are mandatory (rule 3).
SCORING_FUNCTIONS = {"match_job", "score_answer", "hire_confidence"}
