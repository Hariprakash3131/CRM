"""Seed data: permission catalogue, the 8 system roles and the brief 4A matrix.

This is the *default* only. After seeding, Admin edits role_permissions in the app; code never
checks role names (CLAUDE.md rule 2). Scope meanings (build guide A4):
  all = whole company · team = user's team · own = records the user owns ·
  assigned = records assigned to the user (interviewer) / shared with the client.
"""

from __future__ import annotations

# module -> actions available in that module
CATALOGUE: dict[str, list[str]] = {
    "jobs": ["create", "read", "update", "delete", "approve"],
    "candidates": ["create", "read", "update", "delete", "export"],
    "screening": ["read", "override"],
    "aptitude": ["create", "read", "update", "delete", "take"],
    "proctoring": ["read", "review"],
    "interviews": [
        "create",
        "read",
        "update",
        "delete",
        "approve",
        "feedback",
        "attend",
        "reschedule",
    ],
    "recordings": ["read"],
    "offers": ["create", "read", "update", "delete", "approve", "accept"],
    "onboarding": ["create", "read", "update", "delete", "approve", "upload"],
    "reports": ["read", "export"],
    "settings": ["create", "read", "update", "delete"],
    "audit": ["read", "export"],
    "messages": ["create", "read", "update", "delete"],
}

CRUD = ["create", "read", "update", "delete"]


def _grant(module: str, actions: list[str], scope: str) -> list[tuple[str, str, str]]:
    return [(module, action, scope) for action in actions]


SUPER_ADMIN = "Super Admin"

# (name, user_type, description, [(module, action, scope), ...])
SYSTEM_ROLES: list[tuple[str, str, str, list[tuple[str, str, str]]]] = [
    (
        SUPER_ADMIN,
        "staff",
        "Our support team: every permission",
        [(m, a, "all") for m, actions in CATALOGUE.items() for a in actions],
    ),
    (
        "Admin",
        "staff",
        "Company setup, users, roles, settings, integrations, billing",
        _grant("jobs", CRUD, "all")
        + _grant("candidates", CRUD + ["export"], "all")
        + _grant("screening", ["read"], "all")
        + _grant("aptitude", CRUD, "all")
        + _grant("proctoring", ["read"], "all")
        + _grant("interviews", CRUD, "all")
        + _grant("recordings", ["read"], "all")
        + _grant("offers", CRUD + ["approve"], "all")
        + _grant("onboarding", CRUD, "all")
        + _grant("reports", ["read", "export"], "all")
        + _grant("settings", CRUD, "all")
        + _grant("audit", ["read", "export"], "all")
        + _grant("messages", CRUD, "all"),
    ),
    (
        "HR Manager",
        "staff",
        "All jobs and candidates, HR interview, selection, offers, onboarding",
        _grant("jobs", CRUD + ["approve"], "all")
        + _grant("candidates", CRUD + ["export"], "all")
        + _grant("screening", ["read", "override"], "all")
        + _grant("aptitude", CRUD, "all")
        + _grant("proctoring", ["read", "review"], "all")
        + _grant("interviews", CRUD + ["approve", "feedback"], "all")
        + _grant("recordings", ["read"], "all")
        + _grant("offers", CRUD + ["approve"], "all")
        + _grant("onboarding", CRUD + ["approve"], "all")
        + _grant("reports", ["read", "export"], "all")
        + _grant("settings", ["read"], "all")
        + _grant("audit", ["read"], "all")
        + _grant("messages", CRUD, "all"),
    ),
    (
        "Recruiter",
        "staff",
        "Own jobs, candidates, screening, scheduling, follow-ups",
        _grant("jobs", ["create", "read", "update"], "own")
        + _grant("candidates", ["create", "read", "update"], "own")
        + _grant("screening", ["read", "override"], "own")
        + _grant("aptitude", ["create", "read", "update"], "all")
        + _grant("proctoring", ["read", "review"], "own")
        + _grant("interviews", ["create", "read", "update"], "own")
        + _grant("recordings", ["read"], "own")
        + _grant("offers", ["create"], "own")
        + _grant("onboarding", ["read"], "own")
        + _grant("reports", ["read"], "own")
        + _grant("messages", ["read"], "all"),
    ),
    (
        "Interviewer",
        "staff",
        "Assigned interviews only: candidate profile, feedback and score",
        _grant("jobs", ["read"], "assigned")
        + _grant("candidates", ["read"], "assigned")
        + _grant("screening", ["read"], "assigned")
        + _grant("aptitude", ["read"], "all")
        + _grant("interviews", ["read", "update", "feedback"], "assigned")
        + _grant("recordings", ["read"], "assigned")
        + _grant("reports", ["read"], "own"),
    ),
    (
        "Management",
        "staff",
        "Dashboards and reports only (read-only)",
        _grant("jobs", ["read"], "all")
        + _grant("candidates", ["read"], "all")
        + _grant("screening", ["read"], "all")
        + _grant("interviews", ["read"], "all")
        + _grant("offers", ["read"], "all")
        + _grant("reports", ["read", "export"], "all"),
    ),
    (
        "Client",
        "client",
        "Client portal: own jobs, shared candidates, comments, approve / reject",
        _grant("jobs", ["read", "approve"], "assigned")
        + _grant("candidates", ["read"], "assigned")
        + _grant("screening", ["read"], "assigned")
        + _grant("interviews", ["read", "feedback"], "assigned")
        + _grant("recordings", ["read"], "assigned")
        + _grant("offers", ["read"], "assigned")
        + _grant("reports", ["read"], "assigned"),
    ),
    (
        "Candidate",
        "candidate",
        "Candidate portal: apply, chatbot, tests, interviews, status, offer, documents",
        _grant("jobs", ["read"], "all")
        + _grant("candidates", ["read", "update"], "own")
        + _grant("screening", ["read"], "own")
        + _grant("aptitude", ["take"], "own")
        + _grant("interviews", ["attend", "reschedule"], "own")
        + _grant("offers", ["read", "accept"], "own")
        + _grant("onboarding", ["read", "upload"], "own"),
    ),
]

# Defaults from brief §6 ("All numbers below are defaults; Admin can change them").
DEFAULT_SETTINGS: dict[str, object] = {
    "screening.weights": {
        "skills": 40,
        "experience": 25,
        "projects": 15,
        "qualification": 10,
        "other": 10,
    },
    "screening.cutoffs": {"shortlist": 60, "review": 40},
    "screening.blind_mode": False,
    "aptitude.pass_percent": 50,
    "proctoring.third_strike_action": "freeze",  # or "terminate"
    "proctoring.violation_points": {
        "no_face": 15,
        "multiple_faces": 25,
        "looking_away": 5,
        "voice_detected": 10,
        "tab_switch": 10,
        "fullscreen_exit": 10,
        "screen_share_stopped": 15,
        "copy_paste": 10,
        "phone_detected": 25,
    },
    "round1.weights": {
        "technical": 35,
        "problem_solving": 25,
        "practical": 20,
        "communication": 10,
        "confidence": 10,
    },
    "round1.pass_percent": 60,
    "round2.pass_percent": 60,
    "interviews.reschedule_limit": 1,
    "offer.validity_days": 7,
    "offer.reminder_day": 5,
    "retention.recording_days": 90,
    "clients.can_view_recordings": False,
    "reports.daily_summary_roles": ["Management"],
}

# Default message templates (en). Teams translate / add ta, hi in the templates screen.
DEFAULT_TEMPLATES: list[dict[str, str]] = [
    {
        "code": "otp_login",
        "channel": "email",
        "subject": "Your login code",
        "body": (
            "Hello {{ name }},\n\nYour {{ company }} login code is {{ code }}. "
            "It expires in {{ minutes }} minutes. Do not share it with anyone.\n"
        ),
    },
    {
        "code": "otp_offer_accept",
        "channel": "email",
        "subject": "Code to accept your offer",
        "body": (
            "Hello {{ name }},\n\nUse {{ code }} to accept your offer from {{ company }}. "
            "It expires in {{ minutes }} minutes.\n"
        ),
    },
    {
        "code": "welcome_staff",
        "channel": "email",
        "subject": "Welcome to {{ company }} CRM",
        "body": "Hello {{ name }},\n\nYour account has been created. Sign in at {{ login_url }}.\n",
    },
    {
        "code": "application_received",
        "channel": "email",
        "subject": "We received your application: {{ job_title }}",
        "body": (
            "Hello {{ name }},\n\nThank you for applying for {{ job_title }} at {{ company }}. "
            "Your reference is {{ reference }}. We will email you about the next steps.\n\n"
            "You can ask us to download or delete your data at any time.\n"
        ),
    },
    {
        "code": "screening_shortlisted",
        "channel": "email",
        "subject": "Good news about your application: {{ job_title }}",
        "body": (
            "Hello {{ name }},\n\nYour profile has been shortlisted for {{ job_title }} at "
            "{{ company }}. We will send you the next step (an online aptitude test) shortly.\n"
        ),
    },
    {
        "code": "screening_shortlisted",
        "channel": "whatsapp",
        "subject": "",
        "body": (
            "Hello {{ name }}, you are shortlisted for {{ job_title }} at {{ company }}. "
            "Watch your email for the next step."
        ),
    },
    {
        "code": "aptitude_invite",
        "channel": "email",
        "subject": "Your online aptitude test for {{ job_title }}",
        "body": (
            "Hello {{ name }},\n\nPlease take the {{ test_name }} ({{ duration }} minutes) for "
            "{{ job_title }} at {{ company }}: {{ link }}\n\nThe link works until {{ expires }}. "
            "You need a laptop with a camera, microphone and screen sharing. The test is "
            "proctored and recorded only after you agree.\n"
        ),
    },
    {
        "code": "aptitude_invite",
        "channel": "whatsapp",
        "subject": "",
        "body": (
            "Hello {{ name }}, your aptitude test for {{ job_title }} is ready: {{ link }} "
            "(valid until {{ expires }})."
        ),
    },
    {
        "code": "round1_pick_slot",
        "channel": "email",
        "subject": "You passed the aptitude test: pick your Round 1 slot",
        "body": (
            "Hello {{ name }},\n\nWell done! You passed the aptitude test for {{ job_title }}. "
            "Choose a time for your Round 1 AI interview at {{ portal_url }} or send "
            "'book a slot' to our WhatsApp assistant.\n"
        ),
    },
    {
        "code": "data_export_ready",
        "channel": "email",
        "subject": "Your data from {{ company }} is ready",
        "body": (
            "Hello {{ name }},\n\nThe copy of your data is ready to download in the candidate "
            "portal: {{ portal_url }}\nThe file is kept for {{ days }} days.\n"
        ),
    },
    {
        "code": "daily_summary",
        "channel": "email",
        "subject": "Hiring summary for {{ date }}",
        "body": (
            "Hello {{ name }},\n\nHiring at {{ company }} on {{ date }}:\n"
            "- Open jobs: {{ open_jobs }}\n"
            "- New applications: {{ applications_yesterday }} (last 7 days: "
            "{{ applications_week }})\n"
            "- Interviews today: {{ interviews_today }}\n"
            "- Offers sent: {{ offers_sent }}, accepted: {{ offers_accepted }}\n"
            "- Joinings: {{ joinings }}\n"
            "- Integrity reviews waiting: {{ integrity_pending }}\n"
            "- Average time to hire: {{ time_to_hire }} days\n\n"
            "Full dashboard: {{ dashboard_url }}\n"
        ),
    },
    {
        "code": "offer_sent",
        "channel": "email",
        "subject": "Your offer from {{ company }}: {{ designation }}",
        "body": (
            "Hello {{ name }},\n\nCongratulations! {{ company }} is happy to offer you the role "
            "of {{ designation }}. Read the offer letter and accept or decline it in the "
            "candidate portal: {{ portal_url }}\n\nThe offer is valid until {{ valid_until }}. "
            "You will accept it with a one-time code sent to this email.\n"
        ),
    },
    {
        "code": "offer_reminder",
        "channel": "email",
        "subject": "Reminder: your offer is valid until {{ valid_until }}",
        "body": (
            "Hello {{ name }},\n\nYour offer for {{ designation }} at {{ company }} is valid "
            "until {{ valid_until }}. Please accept or decline it here: {{ portal_url }}\n"
        ),
    },
    {
        "code": "document_rejected",
        "channel": "email",
        "subject": "Please upload your {{ document }} again",
        "body": (
            "Hello {{ name }},\n\nWe could not accept your {{ document }}: {{ reason }}\n\n"
            "Please upload it again in the candidate portal: {{ portal_url }}\n"
        ),
    },
    {
        "code": "joining_reminder",
        "channel": "email",
        "subject": "See you on {{ joining_date }}",
        "body": (
            "Hello {{ name }},\n\nThis is a reminder that you join {{ company }} as "
            "{{ job_title }} on {{ joining_date }}. We look forward to welcoming you.\n"
        ),
    },
    {
        "code": "round2_invite",
        "channel": "email",
        "subject": "Round 2 for {{ job_title }}: {{ title }}",
        "body": (
            "Hello {{ name }},\n\nCongratulations on passing Round 1. Your Round 2 test "
            "({{ title }}, {{ duration }} minutes) is ready in the candidate portal: "
            "{{ portal_url }}\n\nThe code runs in your browser; copy / paste and tab switches "
            "are recorded.\n"
        ),
    },
    {
        "code": "interview_scheduled",
        "channel": "email",
        "subject": "Your {{ round }} is scheduled: {{ when }}",
        "body": (
            "Hello {{ name }},\n\nYour {{ round }} for {{ job_title }} at {{ company }} is on "
            "{{ when }}. Join here: {{ portal_url }} {{ meeting_link }}\n\nNeed another time? "
            "You can reschedule once from the portal.\n"
        ),
    },
    {
        "code": "interview_scheduled",
        "channel": "whatsapp",
        "subject": "",
        "body": "Hello {{ name }}, your {{ round }} for {{ job_title }} is on {{ when }}. "
        "Join: {{ portal_url }}",
    },
    {
        "code": "interview_reminder",
        "channel": "email",
        "subject": "Reminder: {{ round }} in {{ hours }} hour(s)",
        "body": (
            "Hello {{ name }},\n\nThis is a reminder of your {{ round }} for {{ job_title }} on "
            "{{ when }}. Join here: {{ portal_url }} {{ meeting_link }}\n"
        ),
    },
    {
        "code": "interview_reminder",
        "channel": "whatsapp",
        "subject": "",
        "body": "Reminder: your {{ round }} for {{ job_title }} starts {{ when }}. "
        "Join: {{ portal_url }}",
    },
    {
        "code": "interview_missed",
        "channel": "email",
        "subject": "We missed you at your {{ round }}",
        "body": (
            "Hello {{ name }},\n\nYou did not join your {{ round }} for {{ job_title }}. You can "
            "pick one more slot here: {{ portal_url }}. If you miss the next one, we will close "
            "your application.\n"
        ),
    },
    {
        "code": "interview_missed",
        "channel": "whatsapp",
        "subject": "",
        "body": "Hello {{ name }}, you missed your {{ round }}. Pick one more slot: "
        "{{ portal_url }}",
    },
    {
        # Chatbot replies on WhatsApp (inside the 24-hour customer-service window)
        "code": "chat_reply",
        "channel": "whatsapp",
        "subject": "",
        "body": "{{ text }}",
    },
    {
        "code": "screening_not_qualified",
        "channel": "email",
        "subject": "Your application for {{ job_title }}",
        "body": (
            "Hello {{ name }},\n\nThank you for your interest in {{ job_title }} at {{ company }}. "
            "After reviewing your profile we will not move forward for this role. We will keep "
            "your profile for future openings that match your skills.\n"
        ),
    },
]

# Application sources every company starts with (brief §5 step 2 + job portals). Admin can add more.
DEFAULT_SOURCES: list[tuple[str, str, str]] = [
    ("career-page", "Career page", "career_page"),
    ("candidate-portal", "Candidate portal", "candidate_portal"),
    ("naukri", "Naukri", "job_portal"),
    ("linkedin", "LinkedIn", "job_portal"),
    ("indeed", "Indeed", "job_portal"),
    ("whatsapp", "WhatsApp", "whatsapp"),
    ("referral", "Employee referral", "referral"),
    ("bulk-upload", "Bulk CV upload", "bulk_upload"),
    ("email", "Application email", "email"),
    ("chatbot", "Chatbot", "chatbot"),
]
