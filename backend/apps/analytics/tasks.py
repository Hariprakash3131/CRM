from celery import shared_task


@shared_task
def daily_summary() -> dict:
    """Beat, every morning: the day's numbers to Management (company setting for roles)."""
    from apps.analytics.services.daily import send_all

    return send_all()
