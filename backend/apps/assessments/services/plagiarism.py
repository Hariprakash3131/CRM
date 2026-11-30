"""Copied-code check against other candidates (brief §6.3 "plagiarism check").

Code is normalised to tokens first: comments removed, identifiers → V, strings → S, numbers → N,
language keywords and operators kept. Renaming variables or editing comments therefore does
not hide a copy. Similarity = Jaccard index of token 5-grams (0–1).
"""

from __future__ import annotations

import re
from decimal import Decimal

from django.conf import settings
from django.db.models import Q

from apps.assessments.models import PlagiarismMatch, Submission

K = 5
MIN_TOKENS = 25  # tiny solutions look alike by nature; do not flag them
KEEP_MATCHES = Decimal("0.50")
KEYWORDS = set(
    """
    and as assert async await break case catch class const continue def default del do elif
    else enum except export extends false final finally for from function if implements import
    in instanceof interface is lambda let new none nonlocal not null or pass private protected
    public raise return self static struct super switch this throw throws true try typeof var
    void while with yield int long float double char bool boolean string list dict set map
    vector print println printf scanf cin cout endl include using namespace std
    """.split()
)
_TOKEN = re.compile(
    r"""(?P<s>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`)
      |(?P<n>\b\d+(?:\.\d+)?\b)
      |(?P<w>[A-Za-z_]\w*)
      |(?P<o>==|!=|<=|>=|&&|\|\||<<|>>|\+\+|--|->|::|[-+*/%=<>!&|^~?:;,.(){}\[\]])""",
    re.VERBOSE,
)
_COMMENTS = re.compile(r"/\*.*?\*/|//[^\n]*|#[^\n]*|-- [^\n]*", re.DOTALL)


def tokens(code: str) -> list[str]:
    out = []
    for m in _TOKEN.finditer(_COMMENTS.sub(" ", code or "")):
        if m.group("s"):
            out.append("S")
        elif m.group("n"):
            out.append("N")
        elif m.group("w"):
            word = m.group("w")
            out.append(word.lower() if word.lower() in KEYWORDS else "V")
        else:
            out.append(m.group("o"))
    return out


def shingles(code: str) -> set[tuple]:
    t = tokens(code)
    return {tuple(t[i : i + K]) for i in range(max(0, len(t) - K + 1))}


def similarity(a: str, b: str) -> float:
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def check(submission: Submission) -> list[PlagiarismMatch]:
    """Compare a final submission with other candidates' final submissions of the same problem
    in the same company. Keeps matches ≥ 0.50; flags ≥ PLAGIARISM_FLAG_AT (default 0.85)."""
    PlagiarismMatch.objects.filter(submission=submission).delete()
    if len(tokens(submission.code)) < MIN_TOKENS:
        return []
    candidate_id = submission.attempt.application.candidate_id
    others = (
        Submission.objects.filter(
            company_id=submission.company_id, problem_id=submission.problem_id, is_final=True
        )
        .exclude(Q(pk=submission.pk) | Q(attempt__application__candidate_id=candidate_id))
        .order_by("-created_at")[:500]
    )
    flag_at = Decimal(str(settings.PLAGIARISM_FLAG_AT))
    mine, created = shingles(submission.code), []
    for other in others:
        theirs = shingles(other.code)
        if not theirs:
            continue
        sim = Decimal(len(mine & theirs) / len(mine | theirs)).quantize(Decimal("0.001"))
        if sim >= KEEP_MATCHES:
            created.append(
                PlagiarismMatch(
                    company_id=submission.company_id,
                    submission=submission,
                    other_submission=other,
                    similarity=sim,
                    flagged=sim >= flag_at,
                )
            )
    return PlagiarismMatch.objects.bulk_create(created)
