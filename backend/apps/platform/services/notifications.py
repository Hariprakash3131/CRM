from __future__ import annotations

from apps.platform.models import Notification, User


def notify(user: User, *, kind: str, title: str, body: str = "", link: str = "") -> Notification:
    """In-app notification (bell). Use the messaging service for email / SMS / WhatsApp."""
    return Notification.objects.create(
        company_id=user.company_id, user=user, kind=kind, title=title, body=body, link=link
    )
