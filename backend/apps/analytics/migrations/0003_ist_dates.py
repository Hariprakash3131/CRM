"""Reporting dates in Indian Standard Time (views re-created; grants kept)."""

from django.db import migrations

from apps.analytics.migrations import _views


class Migration(migrations.Migration):
    dependencies = [("analytics", "0002_dashboard_views")]

    operations = [
        migrations.RunPython(_views.create_all, migrations.RunPython.noop, elidable=False)
    ]
