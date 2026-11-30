"""Shared helper: (re)create every view in views_sql.VIEWS and grant SELECT to the reporting user."""

from django.conf import settings

from apps.analytics.views_sql import VIEWS


def create_all(apps, schema_editor):
    conn = schema_editor.connection
    db = conn.settings_dict["NAME"]
    grantee = getattr(settings, "REPORTING_DB_USER", "")
    with conn.cursor() as cursor:
        for name, sql in VIEWS.items():
            cursor.execute(f"CREATE OR REPLACE SQL SECURITY DEFINER VIEW `{name}` AS {sql}")
            if grantee:
                cursor.execute(f"GRANT SELECT ON `{db}`.`{name}` TO {grantee}")
