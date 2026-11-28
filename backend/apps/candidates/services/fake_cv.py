"""Fake / copied CV checks (brief §6.1): same text as another CV, impossible dates, overlapping
jobs. Rule-based, no AI; results go to cv_flags for a recruiter to confirm or dismiss."""

from __future__ import annotations

import re
from datetime import date

from apps.candidates.models import CandidateFile, CvFlag

K = CvFlag.Kind
EARLIEST_YEAR = 1960
OVERLAP_GRACE_MONTHS = 1  # notice-period overlap between two jobs is normal


def normalised(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


def _ym(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    m = re.match(r"^(\d{4})-(\d{1,2})", str(value))
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    return (y, mo) if 1 <= mo <= 12 else None


def _idx(ym: tuple[int, int]) -> int:
    return ym[0] * 12 + ym[1] - 1


def check_dates(experience: list[dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    now = (today.year, today.month)
    problems = []
    for job in experience:
        start, end = _ym(job.get("start")), _ym(job.get("end"))
        label = f"{job.get('title', '')} at {job.get('company', '')}".strip()
        if start and _idx(start) > _idx(now):
            problems.append({"job": label, "problem": "starts in the future"})
        if end and not job.get("is_current") and _idx(end) > _idx(now):
            problems.append({"job": label, "problem": "ends in the future"})
        if start and end and _idx(end) < _idx(start):
            problems.append({"job": label, "problem": "ends before it starts"})
        if start and start[0] < EARLIEST_YEAR:
            problems.append({"job": label, "problem": f"starts before {EARLIEST_YEAR}"})
    return problems


def check_overlaps(experience: list[dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    now = _idx((today.year, today.month))
    spans = []
    for job in experience:
        start = _ym(job.get("start"))
        end = now if job.get("is_current") else _ym(job.get("end"))
        if start and end is not None:
            end_i = end if isinstance(end, int) else _idx(end)
            if end_i >= _idx(start):
                spans.append(
                    (_idx(start), end_i, f"{job.get('title', '')} at {job.get('company', '')}")
                )
    spans.sort()
    found = []
    for i, (s1, e1, a) in enumerate(spans):
        for s2, e2, b in spans[i + 1 :]:
            months = min(e1, e2) - max(s1, s2)
            if months > OVERLAP_GRACE_MONTHS:
                found.append({"jobs": [a.strip(), b.strip()], "months": months})
    return found


def run_checks(file: CandidateFile, experience: list[dict]) -> list[CvFlag]:
    """Create open flags (once per kind per file). Returns the new flags."""
    new: list[CvFlag] = []
    existing = set(CvFlag.objects.filter(file=file).values_list("kind", flat=True))

    def flag(kind, detail):
        if kind not in existing:
            new.append(
                CvFlag.objects.create(
                    company_id=file.company_id,
                    candidate_id=file.candidate_id,
                    file=file,
                    kind=kind,
                    detail=detail,
                )
            )

    if file.text_hash:
        twins = (
            CandidateFile.objects.filter(company_id=file.company_id, text_hash=file.text_hash)
            .exclude(candidate_id=file.candidate_id)
            .values_list("candidate_id", flat=True)
            .distinct()[:5]
        )
        if twins:
            flag(K.DUPLICATE_TEXT, {"other_candidate_ids": list(twins)})
    dates = check_dates(experience)
    if dates:
        flag(K.IMPOSSIBLE_DATES, {"problems": dates})
    overlaps = check_overlaps(experience)
    if overlaps:
        flag(K.OVERLAPPING_JOBS, {"overlaps": overlaps})
    return new
