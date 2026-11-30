"""Hiring beat tasks."""

from __future__ import annotations

from celery import shared_task


@shared_task
def offer_clock() -> dict:
    """Day-5 reminder and expiry after the validity (brief §6.4)."""
    from apps.hiring.services.offers import run_offer_clock

    return run_offer_clock()


@shared_task
def joining_reminders() -> int:
    from apps.hiring.services.offers import joining_reminders as run

    return run()
