"""HR interview decision, Hire Confidence report and next-best candidate."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.ai_engine import service as ai
from apps.aptitude.models import TestAttempt
from apps.assessments.models import AssessmentAttempt
from apps.candidates.models import ScreeningResult, TimelineEvent
from apps.candidates.services.status import change_status
from apps.hiring.models import HireConfidenceReport, HRFeedback
from apps.hiring.services.clients import HiringError
from apps.hiring.services.pdf import render_html, to_pdf
from apps.interviews.models import Interview, InterviewRound
from apps.jobs.models import Application
from apps.platform.services.audit import log_event
from common.statuses import CandidateStatus, HRDecision
from common.storage import put_file

MIN_REASON = 10
HR_STAGE = {CandidateStatus.HR_INTERVIEW, CandidateStatus.ON_HOLD}
NEXT_BEST_STATUSES = [
    CandidateStatus.ON_HOLD,
    CandidateStatus.HR_INTERVIEW,
    CandidateStatus.CLIENT_APPROVED,
    CandidateStatus.ROUND2_PASSED,
    CandidateStatus.ROUND1_PASSED,
]


@transaction.atomic
def hr_feedback(
    application: Application,
    *,
    decision: str,
    reason: str,
    notes: str = "",
    actor,
    interview=None,
    request=None,
) -> HRFeedback:
    reason = (reason or "").strip()
    if decision not in HRDecision.values:
        raise HiringError("invalid_decision", "Choose Selected, Rejected or On hold.")
    if len(reason) < MIN_REASON:
        raise HiringError(
            "reason_required",
            f"Write the reason for the decision (at least {MIN_REASON} characters).",
        )
    application = Application.objects.select_for_update().get(pk=application.pk)
    if application.status not in HR_STAGE:
        raise HiringError("not_at_hr_stage", "The candidate is not at the HR interview stage.", 409)
    fb = HRFeedback.objects.create(
        company_id=application.company_id,
        application=application,
        interview=interview,
        decided_by=actor,
        decision=decision,
        reason=reason,
        notes=notes,
    )
    change_status(application, decision, actor=actor, reason=reason)
    if interview is not None:
        Interview.objects.filter(pk=interview.pk).update(
            status="completed", ended_at=timezone.now()
        )
    log_event(
        company=application.company_id,
        actor=actor,
        action=f"hr.{decision}",
        obj=application,
        reason=reason,
        changes={"feedback": fb.pk},
        request=request,
    )
    return fb


# ------------------------------------------------------------------ Hire Confidence


def round_summary(application: Application) -> dict:
    screening = ScreeningResult.objects.filter(application=application).order_by("-id").first()
    aptitude = (
        TestAttempt.objects.filter(invite__application=application, percent__isnull=False)
        .order_by("-id")
        .first()
    )
    round1 = (
        Interview.objects.filter(
            application=application, round=InterviewRound.ROUND1, score__isnull=False
        )
        .order_by("-id")
        .first()
    )
    round2 = (
        AssessmentAttempt.objects.filter(application=application, percent__isnull=False)
        .order_by("-id")
        .first()
    )
    out = {}
    if screening:
        out["screening_score"] = float(screening.score)
    if aptitude:
        out["aptitude_percent"] = float(aptitude.percent)
        out["integrity_score"] = int(aptitude.integrity_score)
        if aptitude.review_status == "pending":
            out["integrity_review"] = "pending"
    if round1:
        out["round1_score"] = float(round1.score)
    if round2:
        out["round2_percent"] = float(round2.percent)
    return out


HC_TEMPLATE = """<h1>Hire Confidence report</h1>
<p class="muted">{{ company }} · {{ job }} · generated {{ generated }} · AI recommendation only;
the hiring decision is made by HR.</p>
<h2>{{ candidate }} — {{ score }} / 100 ({{ recommendation }})</h2>
<p>{{ reason }}</p>
<table><tr><th>Round</th><th>Result</th></tr>
{% for label, value in rounds %}<tr><td>{{ label }}</td><td>{{ value }}</td></tr>{% endfor %}
</table>
<h2>Strengths</h2><ul>{% for s in strengths %}<li>{{ s }}</li>{% endfor %}</ul>
<h2>Risks</h2><ul>{% for r in risks %}<li>{{ r }}</li>{% endfor %}</ul>
<h2>Evidence</h2><ul>{% for e in evidence %}<li>{{ e }}</li>{% endfor %}</ul>
"""
ROUND_LABELS = {
    "screening_score": "AI screening match (%)",
    "aptitude_percent": "Aptitude test (%)",
    "integrity_score": "Integrity score",
    "round1_score": "Round 1 AI interview (%)",
    "round2_percent": "Round 2 (%)",
}


def hire_confidence(application: Application, *, actor=None) -> HireConfidenceReport:
    job = application.job
    summary = round_summary(application)
    outcome = ai.hire_confidence(job.company, job=job, summary=summary, obj=application)
    d = outcome.data
    html = render_html(
        HC_TEMPLATE,
        {
            "company": job.company.name,
            "job": job.title,
            "candidate": application.candidate.full_name,
            "generated": timezone.localtime().strftime("%d %b %Y %H:%M"),
            "score": d["score"],
            "recommendation": d["recommendation"].replace("_", " "),
            "reason": d["reason"],
            "rounds": [(ROUND_LABELS[k], v) for k, v in summary.items() if k in ROUND_LABELS],
            "strengths": d["strengths"],
            "risks": d["risks"],
            "evidence": d["evidence"],
        },
    )
    path = f"companies/{job.company_id}/hire-confidence/{application.pk}-{uuid.uuid4().hex}.pdf"
    put_file(path, to_pdf(html))
    report = HireConfidenceReport.objects.create(
        company_id=application.company_id,
        application=application,
        ai_result=outcome.result,
        score=Decimal(str(d["score"])),
        summary=f"{d['recommendation']}: {d['reason']}",
        evidence=d["evidence"],
        pdf_path=path,
    )
    TimelineEvent.objects.create(
        company_id=application.company_id,
        candidate_id=application.candidate_id,
        application=application,
        kind="hire_confidence",
        title=f"Hire Confidence {d['score']} ({d['recommendation'].replace('_', ' ')})",
        payload={"report_id": report.pk},
        actor=actor,
    )
    return report


# ------------------------------------------------------------------ next best


def next_best(application: Application, limit: int = 5) -> list[dict]:
    """Other candidates for the same job, best first (Hire Confidence, else round results)."""
    others = (
        Application.objects.filter(job_id=application.job_id, status__in=NEXT_BEST_STATUSES)
        .exclude(pk=application.pk)
        .exclude(offers__status__in=["sent", "accepted"])
        .select_related("candidate")
        .distinct()
    )
    ranked = []
    for app in others[:50]:
        hc = app.hire_confidence_reports.order_by("-id").first()
        rounds = round_summary(app)
        keys = ("round2_percent", "round1_score", "aptitude_percent", "screening_score")
        fallback = [rounds[k] for k in keys if k in rounds]
        score = float(hc.score) if hc else (sum(fallback) / len(fallback) if fallback else 0)
        ranked.append(
            {
                "application": app.pk,
                "candidate": app.candidate_id,
                "candidate_name": app.candidate.full_name,
                "status": app.status,
                "score": round(score, 2),
                "basis": "hire_confidence" if hc else "round_results",
                "rounds": rounds,
            }
        )
    ranked.sort(key=lambda r: -r["score"])
    return ranked[:limit]
