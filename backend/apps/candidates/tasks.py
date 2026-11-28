"""Celery tasks for M3 (ids only through Redis)."""

from __future__ import annotations

from celery import shared_task


@shared_task(acks_late=True)
def screen_application(application_id: int) -> str:
    from apps.candidates.services.screening import screen_application as run

    return run(application_id)
