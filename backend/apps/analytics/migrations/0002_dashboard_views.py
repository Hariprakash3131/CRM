"""Re-create the reporting views with the dashboard filter columns and add the new views
(vw_jobs, vw_funnel_reached, vw_round2_stats, vw_hiring_costs, vw_open_applications).
Runs as crm_migrate; crm_report gets SELECT on each view only."""

from django.db import migrations

from apps.analytics.migrations import _views


class Migration(migrations.Migration):
    dependencies = [
        ("analytics", "0001_reporting_views"),
        ("assessments", "0003_rubric_review_project"),
        ("hiring", "0002_initial"),
    ]

    operations = [migrations.RunPython(_views.create_all, migrations.RunPython.noop,
                                       elidable=False)]
