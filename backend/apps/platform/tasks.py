"""Celery autodiscovery entry point: the worker imports `<app>.tasks`, so re-export here."""

from apps.platform.messaging.tasks import deliver_message

__all__ = ["deliver_message"]
