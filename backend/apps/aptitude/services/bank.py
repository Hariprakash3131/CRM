"""Question bank CSV import and test invitations."""

from __future__ import annotations

import csv
import io
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.aptitude.models import (
    AttemptStatus,
    Difficulty,
    Question,
    QuestionKind,
    TestAttempt,
    TestInvite,
)
from apps.aptitude.services.engine import TestError, new_token
from apps.candidates.services.status import change_status
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from common.statuses import CandidateStatus

CSV_COLUMNS = ["topic", "difficulty", "kind", "text", "options", "answer", "marks", "explanation"]
MAX_ROWS = 2000
INVITABLE = {CandidateStatus.SHORTLISTED, CandidateStatus.APTITUDE_INVITED}


def _parse_row(row: dict) -> dict:
    """CSV: options separated by "|"; answer = letters for MCQ ("B" or "A|C"), a number for
    numeric (optionally "42~0.5" for a tolerance)."""
    kind = (row.get("kind") or "mcq_single").strip()
    difficulty = (row.get("difficulty") or "").strip().lower()
    text = (row.get("text") or "").strip()
    if kind not in QuestionKind.values:
        raise ValueError(f"kind must be one of {', '.join(QuestionKind.values)}")
    if difficulty not in Difficulty.values:
        raise ValueError("difficulty must be easy, medium or hard")
    if not text:
        raise ValueError("text is empty")
    raw_answer = (row.get("answer") or "").strip()
    options: list[str] = []
    if kind == QuestionKind.NUMERIC:
        value, _, tol = raw_answer.partition("~")
        try:
            answer = {"value": float(value), "tolerance": float(tol or 0)}
        except ValueError as exc:
            raise ValueError("answer must be a number for numeric questions") from exc
    else:
        options = [o.strip() for o in (row.get("options") or "").split("|") if o.strip()]
        if len(options) < 2:
            raise ValueError("give at least two options separated by |")
        letters = [x.strip().upper() for x in raw_answer.split("|") if x.strip()]
        idx = [ord(x) - ord("A") for x in letters]
        if not idx or any(
            len(x) != 1 or not 0 <= i < len(options) for x, i in zip(letters, idx, strict=True)
        ):
            raise ValueError("answer must be option letters, e.g. B or A|C")
        if kind == QuestionKind.MCQ_SINGLE and len(idx) != 1:
            raise ValueError("a single-answer question needs exactly one answer letter")
        answer = sorted(set(idx))
    try:
        marks = int(row.get("marks") or 1)
    except ValueError as exc:
        raise ValueError("marks must be a whole number") from exc
    if not 1 <= marks <= 20:
        raise ValueError("marks must be between 1 and 20")
    return {
        "topic": (row.get("topic") or "general").strip()[:60],
        "difficulty": difficulty,
        "kind": kind,
        "text": text,
        "options": options,
        "answer": answer,
        "marks": marks,
        "explanation": (row.get("explanation") or "").strip(),
    }


def import_csv(company, content: bytes, *, actor) -> dict:
    """All rows or none: any bad row is reported and nothing is saved."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TestError("csv_encoding", "Save the CSV as UTF-8.") from exc
    reader = csv.DictReader(io.StringIO(text))
    missing = {"difficulty", "text", "answer"} - set(reader.fieldnames or [])
    if missing:
        raise TestError("csv_columns", f"Missing columns: {', '.join(sorted(missing))}.")
    rows, errors = [], []
    for n, row in enumerate(reader, start=2):  # row 1 is the header
        if n - 1 > MAX_ROWS:
            raise TestError("csv_too_long", f"Import at most {MAX_ROWS} questions at a time.")
        try:
            rows.append(_parse_row(row))
        except ValueError as exc:
            errors.append({"row": n, "error": str(exc)})
    if errors:
        return {"created": 0, "errors": errors}
    with transaction.atomic():
        Question.objects.bulk_create(Question(company=company, created_by=actor, **r) for r in rows)
    return {"created": len(rows), "errors": []}


@transaction.atomic
def invite(test, application, *, actor=None) -> tuple[TestInvite, str]:
    """Create (or re-send) the invite. Returns (invite, token); the token is only emailed."""
    if application.company_id != test.company_id:
        raise TestError("not_found", "Application not found.", 404)
    if test.job_id and application.job_id != test.job_id:
        raise TestError("wrong_job", "This test belongs to another job.")
    if application.status not in INVITABLE:
        raise TestError(
            "not_shortlisted", "Only shortlisted candidates can be invited to the test.", 409
        )
    token, hashed = new_token()
    expires = timezone.now() + timedelta(hours=test.validity_hours)
    inv = TestInvite.objects.filter(test=test, application=application).first()
    if inv and inv.attempt.status not in (AttemptStatus.NOT_STARTED, AttemptStatus.PRECHECK):
        raise TestError("already_started", "The candidate has already started this test.", 409)
    if inv:
        inv.token_hash, inv.expires_at = hashed, expires  # re-send: old link stops working
        inv.save(update_fields=["token_hash", "expires_at", "updated_at"])
    else:
        inv = TestInvite.objects.create(
            company_id=test.company_id,
            test=test,
            application=application,
            token_hash=hashed,
            expires_at=expires,
        )
        TestAttempt.objects.create(company_id=test.company_id, invite=inv)
    if application.status != CandidateStatus.APTITUDE_INVITED:
        change_status(application, CandidateStatus.APTITUDE_INVITED, actor=actor)
    cand = application.candidate
    context = {
        "name": cand.full_name,
        "job_title": application.job.title,
        "test_name": test.name,
        "duration": test.duration_min,
        "link": f"{settings.CAREER_SITE_URL}/portal/tests/{token}",
        "expires": timezone.localtime(expires).strftime("%d %b %Y, %I:%M %p"),
    }
    channels = ["email"] + (["whatsapp"] if cand.phone else [])
    for channel in channels:
        try:
            send_message(
                test.company,
                channel=channel,
                to=cand.email if channel == "email" else cand.phone,
                template_code="aptitude_invite",
                context=context,
                related=inv,
            )
        except TemplateNotFound:
            pass
    inv.sent_at = timezone.now()
    inv.save(update_fields=["sent_at", "updated_at"])
    return inv, token
