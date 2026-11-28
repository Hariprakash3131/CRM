"""Reporting views for dashboards (brief §7.2). Read by the crm_report MySQL user only.

Rules (brief 4A "crm_report"): no phone, email, ID documents, recordings or individual salary.
Candidate names are not exposed either; rows carry ids and counts. Recruiter names are staff data.
Views run with SQL SECURITY DEFINER, so crm_report needs SELECT on the views only, never on tables.

If you change a column used here, add a migration that re-creates the affected view.
"""

# Status of an application that "reached shortlist" = it has a shortlisted row in status_history.
_REACHED_SHORTLIST = (
    "EXISTS (SELECT 1 FROM status_history h "
    "WHERE h.application_id = a.id AND h.to_status = 'shortlisted')"
)

VIEWS: dict[str, str] = {
    "vw_job_funnel": """
        SELECT a.company_id, a.job_id, j.title AS job_title, j.client_id,
               a.owner_id AS recruiter_id, a.source_id, a.status, COUNT(*) AS applications
        FROM applications a JOIN jobs j ON j.id = a.job_id
        GROUP BY a.company_id, a.job_id, j.title, j.client_id, a.owner_id, a.source_id, a.status
    """,
    "vw_applications_daily": """
        SELECT a.company_id, DATE(a.applied_at) AS applied_date, a.job_id, a.source_id,
               a.owner_id AS recruiter_id, COUNT(*) AS applications
        FROM applications a
        GROUP BY a.company_id, DATE(a.applied_at), a.job_id, a.source_id, a.owner_id
    """,
    "vw_screening_stats": """
        SELECT s.company_id, a.job_id, a.owner_id AS recruiter_id, s.final_decision AS decision,
               COUNT(*) AS results, ROUND(AVG(s.score), 2) AS avg_score,
               SUM(s.overridden_by_id IS NOT NULL) AS overrides
        FROM screening_results s JOIN applications a ON a.id = s.application_id
        GROUP BY s.company_id, a.job_id, a.owner_id, s.final_decision
    """,
    "vw_aptitude_stats": """
        SELECT t.company_id, i.test_id, a.job_id, COUNT(*) AS attempts,
               SUM(t.passed = 1) AS passed, ROUND(AVG(t.percent), 2) AS avg_percent,
               ROUND(AVG(t.integrity_score), 2) AS avg_integrity,
               SUM(t.review_status = 'pending') AS pending_review
        FROM test_attempts t
        JOIN test_invites i ON i.id = t.invite_id
        JOIN applications a ON a.id = i.application_id
        WHERE t.status IN ('submitted', 'frozen', 'terminated')
        GROUP BY t.company_id, i.test_id, a.job_id
    """,
    "vw_interview_stats": """
        SELECT iv.company_id, a.job_id, iv.round, iv.status, iv.interviewer_id,
               DATE(iv.scheduled_at) AS scheduled_date, COUNT(*) AS interviews,
               ROUND(AVG(iv.score), 2) AS avg_score, SUM(iv.result = 'pass') AS passed
        FROM interviews iv JOIN applications a ON a.id = iv.application_id
        GROUP BY iv.company_id, a.job_id, iv.round, iv.status, iv.interviewer_id,
                 DATE(iv.scheduled_at)
    """,
    "vw_offer_stats": """
        SELECT o.company_id, a.job_id, j.client_id, o.status, DATE(o.sent_at) AS sent_date,
               COUNT(*) AS offers
        FROM offers o
        JOIN applications a ON a.id = o.application_id
        JOIN jobs j ON j.id = a.job_id
        GROUP BY o.company_id, a.job_id, j.client_id, o.status, DATE(o.sent_at)
    """,
    "vw_time_to_hire": """
        SELECT a.company_id, a.job_id, a.id AS application_id, a.owner_id AS recruiter_id,
               a.source_id, a.applied_at, h.joined_at,
               DATEDIFF(h.joined_at, a.applied_at) AS days_to_hire
        FROM applications a
        JOIN (SELECT application_id, MIN(created_at) AS joined_at FROM status_history
              WHERE to_status = 'joined' GROUP BY application_id) h
          ON h.application_id = a.id
    """,
    "vw_cost_per_hire": """
        SELECT j.company_id, j.id AS job_id, j.title AS job_title,
               COALESCE(c.total_cost, 0) AS total_cost, COALESCE(h.hires, 0) AS hires,
               CASE WHEN h.hires > 0 THEN ROUND(c.total_cost / h.hires) END AS cost_per_hire
        FROM jobs j
        LEFT JOIN (SELECT job_id, SUM(amount) AS total_cost FROM hiring_costs
                   WHERE job_id IS NOT NULL GROUP BY job_id) c ON c.job_id = j.id
        LEFT JOIN (SELECT job_id, COUNT(*) AS hires FROM applications
                   WHERE status = 'joined' GROUP BY job_id) h ON h.job_id = j.id
    """,
    "vw_source_quality": f"""
        SELECT s.company_id, s.id AS source_id, s.name AS source_name, s.kind AS source_kind,
               COUNT(a.id) AS applications,
               COALESCE(SUM({_REACHED_SHORTLIST}), 0) AS shortlisted,
               COALESCE(SUM(a.status = 'joined'), 0) AS hires
        FROM sources s LEFT JOIN applications a ON a.source_id = s.id
        GROUP BY s.company_id, s.id, s.name, s.kind
    """,
    "vw_recruiter_performance": f"""
        SELECT u.company_id, u.id AS recruiter_id, u.full_name AS recruiter_name,
               (SELECT COUNT(*) FROM jobs j WHERE j.owner_id = u.id) AS jobs_owned,
               COUNT(a.id) AS applications,
               COALESCE(SUM({_REACHED_SHORTLIST}), 0) AS shortlisted,
               COALESCE(SUM(a.status = 'joined'), 0) AS hires
        FROM users u JOIN applications a ON a.owner_id = u.id
        WHERE u.user_type = 'staff'
        GROUP BY u.company_id, u.id, u.full_name
    """,
    "vw_integrity_pending": """
        SELECT t.company_id, t.id AS attempt_id, i.test_id, i.application_id, a.job_id,
               a.owner_id AS recruiter_id, t.status, t.strikes, t.integrity_score,
               t.review_status, t.submitted_at
        FROM test_attempts t
        JOIN test_invites i ON i.id = t.invite_id
        JOIN applications a ON a.id = i.application_id
        WHERE t.review_status = 'pending'
    """,
}

# Column names that must never appear in a reporting view (checked by tests).
FORBIDDEN_COLUMNS = {
    "email",
    "phone",
    "email_hash",
    "phone_hash",
    "full_name",
    "date_of_birth",
    "gender",
    "photo_path",
    "current_ctc",
    "expected_ctc",
    "ctc",
    "breakup",
    "path",
    "clip_path",
    "audio_path",
    "transcript",
    "text",
}
