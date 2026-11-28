"""Analytics has no tables of its own: it owns the reporting views (vw_*), created by migration
0001 and readable by the crm_report MySQL user only. See apps/analytics/views_sql.py."""
