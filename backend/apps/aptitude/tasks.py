from celery import shared_task


@shared_task
def expire_overdue_attempts() -> int:
    """Beat, every minute: tests past their deadline are auto-submitted (server timer)."""
    from apps.aptitude.services.engine import expire_overdue

    return expire_overdue()
