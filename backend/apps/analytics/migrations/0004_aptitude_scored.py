"""vw_aptitude_stats: count of scored attempts (averages ignore attempts without a score)."""

from django.db import migrations

from apps.analytics.migrations import _views


class Migration(migrations.Migration):
    dependencies = [("analytics", "0003_ist_dates")]

    operations = [
        migrations.RunPython(_views.create_all, migrations.RunPython.noop, elidable=False)
    ]
