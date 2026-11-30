"""Daily summary email to Management (Celery beat). Recipients: active staff holding one of the
roles in the company setting `reports.daily_summary_roles` (default ["Management"])."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.analytics.services import metrics
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.models import Company, User, UserRole
from apps.platform.services.company_settings import get_setting

log = logging.getLogger(__name__)


def recipients(company) -> list[User]:
    roles = get_setting(company, "reports.daily_summary_roles") or ["Management"]
    user_ids = UserRole.objects.filter(company=company, role__name__in=roles).values_list(
        "user_id", flat=True
    )
    return list(User.objects.filter(pk__in=list(user_ids), is_active=True, user_type="staff"))


def send_for(company, today=None) -> int:
    today = today or timezone.localdate()
    yesterday = today - timedelta(days=1)
    day = metrics.Filters(company_id=company.pk, date_from=yesterday, date_to=yesterday)
    s = metrics.summary(metrics.Filters(company_id=company.pk), today=today)
    d = metrics.summary(day, today=today)
    context = {
        "date": yesterday.strftime("%d %b %Y"),
        "open_jobs": s["open_jobs"],
        "applications_yesterday": d["applications"],
        "applications_week": s["applications_week"],
        "interviews_today": s["interviews_today"],
        "offers_sent": d["offers"]["sent"],
        "offers_accepted": d["offers"]["accepted"],
        "joinings": d["joinings"],
        "integrity_pending": s["integrity_flags_pending"],
        "time_to_hire": s["time_to_hire_days"]["average"] or "–",
        "dashboard_url": f"{settings.CAREER_SITE_URL}/app/dashboard",
    }
    sent = 0
    for user in recipients(company):
        try:
            send_message(
                company,
                channel="email",
                to=user.email,
                template_code="daily_summary",
                context={"name": user.full_name, **context},
                related=user,
            )
            sent += 1
        except TemplateNotFound:
            log.warning("daily_summary template missing for company %s", company.pk)
            break
    return sent


def send_all() -> dict:
    return {c.slug: send_for(c) for c in Company.objects.filter(is_active=True, is_platform=False)}
