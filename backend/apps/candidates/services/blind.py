"""Who is hidden by blind mode (brief §6.1): blind is on for the company (or for the job), and
the candidate has not yet been Shortlisted (status history shows it) for any job."""

from __future__ import annotations

from collections.abc import Iterable

from apps.candidates.models import StatusHistory
from apps.jobs.models import Application
from apps.platform.services.company_settings import get_setting
from common.statuses import CandidateStatus


def hidden_ids(company, candidate_ids: Iterable[int], job=None) -> set[int]:
    ids = set(candidate_ids)
    if not ids:
        return set()
    if job is not None:
        from apps.candidates.services.screening import blind_for

        blind = ids if blind_for(job) else set()
    elif get_setting(company, "screening.blind_mode"):
        blind = ids
    else:  # company off, but some jobs may switch blind mode on for themselves
        blind = set(
            Application.objects.filter(
                company=company, candidate_id__in=ids, job__blind_mode=True
            ).values_list("candidate_id", flat=True)
        )
    if not blind:
        return set()
    revealed = set(
        StatusHistory.objects.filter(
            company=company,
            application__candidate_id__in=blind,
            to_status=CandidateStatus.SHORTLISTED,
        ).values_list("application__candidate_id", flat=True)
    )
    return blind - revealed
