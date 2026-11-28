"""Create the reporting views and grant SELECT on each one to the reporting MySQL user only.

Runs as crm_migrate (CLAUDE.md rule 9). settings.REPORTING_DB_USER (default 'crm_report'@'%')
receives SELECT per view; it never gets rights on base tables.
"""

from django.conf import settings
from django.db import migrations

from apps.analytics.views_sql import VIEWS


def _grantee() -> str:
    return getattr(settings, "REPORTING_DB_USER", "")


def create_views(apps, schema_editor):
    conn = schema_editor.connection
    db = conn.settings_dict["NAME"]
    with conn.cursor() as cursor:
        for name, sql in VIEWS.items():
            cursor.execute(f"CREATE OR REPLACE SQL SECURITY DEFINER VIEW `{name}` AS {sql}")
            if _grantee():
                cursor.execute(f"GRANT SELECT ON `{db}`.`{name}` TO {_grantee()}")


def drop_views(apps, schema_editor):
    conn = schema_editor.connection
    db = conn.settings_dict["NAME"]
    with conn.cursor() as cursor:
        for name in VIEWS:
            if _grantee():
                cursor.execute(f"REVOKE IF EXISTS SELECT ON `{db}`.`{name}` FROM {_grantee()}")
            cursor.execute(f"DROP VIEW IF EXISTS `{name}`")


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0001_initial"),
        ("jobs", "0001_initial"),
        ("candidates", "0002_initial"),
        ("ai_engine", "0001_initial"),
        ("chatbot", "0002_initial"),
        ("aptitude", "0002_initial"),
        ("interviews", "0002_initial"),
        ("assessments", "0002_initial"),
        ("hiring", "0002_initial"),
    ]

    operations = [migrations.RunPython(create_views, drop_views, elidable=False)]
