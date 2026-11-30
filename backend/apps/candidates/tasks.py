"""Celery tasks for M3 (ids only through Redis)."""

from __future__ import annotations

from celery import shared_task


@shared_task(acks_late=True)
def screen_application(application_id: int) -> str:
    from apps.candidates.services.screening import screen_application as run

    return run(application_id)


@shared_task(acks_late=True)
def build_data_export(request_id: int) -> str:
    from apps.candidates.services.privacy import build_export

    return build_export(request_id).status


@shared_task
def run_retention() -> dict:
    """Beat, daily: delete recordings / clips / ID photos past the company retention."""
    from apps.candidates.services.privacy import run_retention as run

    return run()
