"""Settings shared by every environment. Values come from env vars (see .env.example)."""

import os
from datetime import timedelta
from pathlib import Path

from celery.schedules import crontab
from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None, *, required: bool = False) -> str:
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Environment variable {name} is required")
    return value or ""


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-never-use-outside-a-laptop-0001")
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "corsheaders",
    "django_filters",
    # project
    "common.apps.CommonConfig",
    "apps.platform",
    "apps.jobs",
    "apps.candidates",
    "apps.ai_engine",
    "apps.chatbot",
    "apps.aptitude",
    "apps.interviews",
    "apps.assessments",
    "apps.hiring",
    "apps.analytics",
]

AUTH_USER_MODEL = "platform.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "common.middleware.SecurityHeadersMiddleware",
]
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# MySQL 8 only. Each process picks its MySQL user via DB_USER:
# api/worker/beat -> crm_app, migrations -> crm_migrate (CI/deploy only).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME", "crm"),
        "USER": env("DB_USER", "crm_app"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", "127.0.0.1"),
        "PORT": env("DB_PORT", "3306"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
        "TEST": {"NAME": "test_crm", "CHARSET": "utf8mb4", "COLLATION": "utf8mb4_0900_ai_ci"},
    }
}
# Dashboards read the vw_* reporting views as crm_report (CLAUDE.md rule 9): SELECT on the views
# only, no base tables. apps.analytics uses this alias and nothing else.
DATABASES["reporting"] = {
    **DATABASES["default"],
    "USER": env("REPORTING_DB_USERNAME", "crm_report"),
    "PASSWORD": env("REPORTING_DB_PASSWORD", env("CRM_REPORT_PASSWORD")),
    "CONN_MAX_AGE": 60,
    "TEST": {"MIRROR": "default"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL = env("REDIS_URL", "redis://127.0.0.1:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "TIMEOUT": 300,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- REST framework -------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "common.authentication.CompanyJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
        "rest_framework.filters.SearchFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Every API is rate limited: per user when signed in, per IP otherwise. Public endpoints
    # (career page, apply, chat, tests) and auth use their own stricter scopes.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.AnonRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "user": env("THROTTLE_USER", "600/min"),
        "anon": env("THROTTLE_ANON", "60/min"),
        "auth": env("THROTTLE_AUTH", "10/min"),
        "public_read": env("THROTTLE_PUBLIC_READ", "120/min"),
        "public_apply": env("THROTTLE_PUBLIC_APPLY", "10/hour"),
        "public_chat": env("THROTTLE_PUBLIC_CHAT", "30/min"),
        "portal_test": env("THROTTLE_PORTAL_TEST", "240/min"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Recruitment & Staffing CRM API",
    "DESCRIPTION": "Live API contract for the AI recruitment CRM. Base path /api/v1.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "UserTypeEnum": "apps.platform.models.UserType",
        "PortalUserTypeEnum": "apps.platform.models.PORTAL_USER_TYPES",
        "ChannelEnum": "apps.platform.models.Channel",
        "LanguageEnum": "apps.platform.models.Language",
        "ScopeEnum": "apps.platform.models.Scope",
        "JobCloseReasonEnum": "common.statuses.JobCloseReason",
        "ScreeningDecisionEnum": "common.statuses.ScreeningDecision",
        "CandidateStatusEnum": "common.statuses.CandidateStatus",
        "ManualStatusEnum": "apps.candidates.serializers.MANUAL_STATUSES",
        "ChatChannelEnum": "apps.chatbot.models.ChatChannel",
        "ChatStateEnum": "apps.chatbot.models.ChatState",
        "PassFailEnum": "apps.interviews.models.PassFail",
        "OfferStatusEnum": "common.statuses.OfferStatus",
        "DocumentStatusEnum": "apps.hiring.models.DocumentStatus",
        "JoiningStatusEnum": "apps.hiring.serializers.JOINING_STATUSES",
        "JobRequestStatusEnum": "apps.hiring.serializers.JOB_REQUEST_STATUSES",
        "CvFlagReviewStatusEnum": "apps.candidates.serializers.CV_FLAG_REVIEW_STATUSES",
    },
}

# --- CORS -----------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
# Token headers sent from the browser without a login: the proctored test (X-Test-Token) and the
# public chat widget (X-Chat-Token). The preflight must allow them next to the default headers.
CORS_ALLOW_HEADERS = (*default_headers, "x-test-token", "x-chat-token")

# --- Celery ---------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", REDIS_URL)
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 14 * 60
# Later phases add reminders, retention and the daily summary.
CELERY_BEAT_SCHEDULE: dict = {
    "privacy-retention": {
        "task": "apps.candidates.tasks.run_retention",
        "schedule": crontab(hour=2, minute=30),
    },
    "daily-summary": {
        "task": "apps.analytics.tasks.daily_summary",
        "schedule": crontab(hour=int(env("DAILY_SUMMARY_HOUR", "8")), minute=0),
    },
    "offer-clock": {
        "task": "apps.hiring.tasks.offer_clock",
        "schedule": 900.0,
    },
    "joining-reminders": {
        "task": "apps.hiring.tasks.joining_reminders",
        "schedule": 24 * 3600.0,
    },
    "expire-overdue-round2": {
        "task": "apps.assessments.tasks.expire_overdue_round2",
        "schedule": 60.0,
    },
    "interview-reminders": {
        "task": "apps.interviews.tasks.send_interview_reminders",
        "schedule": 300.0,
    },
    "interview-no-shows": {
        "task": "apps.interviews.tasks.detect_interview_no_shows",
        "schedule": 300.0,
    },
    "expire-overdue-test-attempts": {
        "task": "apps.aptitude.tasks.expire_overdue_attempts",
        "schedule": 60.0,
    },
    "poll-application-mailboxes": {
        "task": "apps.jobs.tasks.poll_application_mailboxes",
        "schedule": float(env("APP_MAILBOX_POLL_SECONDS", "300")),
    },
}

# --- Field encryption (rule 5) --------------------------------------------
# FIELD_ENCRYPTION_KEYS: comma-separated Fernet keys (first encrypts, all decrypt -> rotation).
# Generate one with: Fernet.generate_key() from cryptography.fernet
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEYS")
FIELD_HASH_KEY = env("FIELD_HASH_KEY")

# --- Portal OTP login -------------------------------------------------------
OTP_TTL_MINUTES = int(env("OTP_TTL_MINUTES", "10"))
OTP_MAX_ATTEMPTS = int(env("OTP_MAX_ATTEMPTS", "5"))
OTP_MAX_REQUESTS_PER_HOUR = int(env("OTP_MAX_REQUESTS_PER_HOUR", "5"))
# Staff password brute force: lock the email after this many wrong passwords
LOGIN_MAX_FAILURES = int(env("LOGIN_MAX_FAILURES", "10"))
LOGIN_LOCK_MINUTES = int(env("LOGIN_LOCK_MINUTES", "15"))

# --- Messaging (apps.platform.messaging) ---------------------------------------
# Provider per channel: console | smtp (email) | msg91 (sms) | whatsapp_cloud (whatsapp)
MESSAGING_PROVIDERS = {
    "email": env("MESSAGING_EMAIL_PROVIDER", "console"),
    "sms": env("MESSAGING_SMS_PROVIDER", "console"),
    "whatsapp": env("MESSAGING_WHATSAPP_PROVIDER", "console"),
}
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "CRM <no-reply@example.test>")
MSG91_AUTH_KEY = env("MSG91_AUTH_KEY")
WHATSAPP_API_VERSION = env("WHATSAPP_API_VERSION", "v20.0")
WHATSAPP_PHONE_NUMBER_ID = env("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_ACCESS_TOKEN = env("WHATSAPP_ACCESS_TOKEN")
# Webhook (P6): GET verify token you type into the Meta app, and the app secret that signs POSTs.
WHATSAPP_VERIFY_TOKEN = env("WHATSAPP_VERIFY_TOKEN")
WHATSAPP_APP_SECRET = env("WHATSAPP_APP_SECRET")
# Company that owns the platform number above (companies with their own number set it in
# Integration kind=whatsapp: {"phone_number_id", "access_token"}).
WHATSAPP_DEFAULT_COMPANY = env("WHATSAPP_DEFAULT_COMPANY")
MARKETPLACE_WEBHOOK_SECRET = env("MARKETPLACE_WEBHOOK_SECRET")

# --- Jobs / career page (apps.jobs) ----------------------------------------------
# Public site (React) base URL, used for links in job feeds; e.g. https://careers.example.test
CAREER_SITE_URL = env("CAREER_SITE_URL", "http://localhost:5173").rstrip("/")
CV_MAX_BYTES = int(env("CV_MAX_BYTES", str(5 * 1024 * 1024)))
BULK_UPLOAD_MAX_FILES = int(env("BULK_UPLOAD_MAX_FILES", "50"))

# --- Scanned CVs: Azure Document Intelligence (prebuilt-read). Empty = scanned CVs wait for review.
AZURE_DOC_INTELLIGENCE_ENDPOINT = env("AZURE_DOC_INTELLIGENCE_ENDPOINT").rstrip("/")
AZURE_DOC_INTELLIGENCE_KEY = env("AZURE_DOC_INTELLIGENCE_KEY")
AZURE_DOC_INTELLIGENCE_API_VERSION = env("AZURE_DOC_INTELLIGENCE_API_VERSION", "2024-11-30")
OCR_TIMEOUT_S = float(env("OCR_TIMEOUT_S", "60"))

# --- Calendars (P8): Outlook via Microsoft Graph (app registration with Calendars.ReadWrite),
# Google Calendar via a service account with domain-wide delegation. Per-company settings live in
# integrations (kind outlook / google); these are the platform defaults. Empty = no sync.
MS_GRAPH_TENANT_ID = env("MS_GRAPH_TENANT_ID")
MS_GRAPH_CLIENT_ID = env("MS_GRAPH_CLIENT_ID")
MS_GRAPH_CLIENT_SECRET = env("MS_GRAPH_CLIENT_SECRET")
MS_GRAPH_ORGANIZER = env("MS_GRAPH_ORGANIZER")
GOOGLE_CALENDAR_CREDENTIALS_JSON = env("GOOGLE_CALENDAR_CREDENTIALS_JSON")
GOOGLE_CALENDAR_ID = env("GOOGLE_CALENDAR_ID")
# Azure Speech (browser STT/TTS through short-lived tokens from /speech/token)
AZURE_SPEECH_KEY = env("AZURE_SPEECH_KEY")
AZURE_SPEECH_REGION = env("AZURE_SPEECH_REGION")

# --- AI engine (apps/ai_engine/service.py is the only caller of Azure OpenAI) ----------
# FAKE mode: deterministic rule-based outputs, no network. Default on until Azure keys exist.
AI_FAKE_MODE = env_bool("AI_FAKE_MODE", True)
AZURE_OPENAI_ENDPOINT = env("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = env("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_DEPLOYMENT = env("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = env(
    "AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"
)
AZURE_OPENAI_API_VERSION = env("AZURE_OPENAI_API_VERSION", "2024-10-21")
AI_TIMEOUT_S = float(env("AI_TIMEOUT_S", "30"))
AI_MAX_OUTPUT_TOKENS = int(env("AI_MAX_OUTPUT_TOKENS", "1500"))
# Prices in rupees per 1,000 tokens — set from the Azure price sheet for your deployment.
AI_PRICE_INR_PER_1K_INPUT = env("AI_PRICE_INR_PER_1K_INPUT", "0.0130")
AI_PRICE_INR_PER_1K_OUTPUT = env("AI_PRICE_INR_PER_1K_OUTPUT", "0.0520")
AI_PRICE_INR_PER_1K_EMBEDDING = env("AI_PRICE_INR_PER_1K_EMBEDDING", "0.0017")
AI_CHAT_HANDOVER_BELOW = float(env("AI_CHAT_HANDOVER_BELOW", "0.5"))

# --- Reporting views (apps/analytics) ------------------------------------------
# MySQL account that gets SELECT on each vw_* view (and nothing else). Empty = no grants.
REPORTING_DB_USER = env("REPORTING_DB_USER", "'crm_report'@'%'")

# --- Files ------------------------------------------------------------------------
# Dev/test store files on disk here; staging/prod use Azure Blob (added with uploads in P4/P5).
LOCAL_BLOB_ROOT = env("LOCAL_BLOB_ROOT", str(BASE_DIR / "media"))
# Azure Blob Storage (short-lived SAS URLs for browser uploads). Empty = signed local URLs (dev).
AZURE_STORAGE_ACCOUNT = env("AZURE_STORAGE_ACCOUNT")
AZURE_STORAGE_KEY = env("AZURE_STORAGE_KEY")
AZURE_STORAGE_CONTAINER = env("AZURE_STORAGE_CONTAINER")
UPLOAD_MAX_BYTES = int(env("UPLOAD_MAX_BYTES", str(25 * 1024 * 1024)))  # 10-second clips

# --- External services (filled in by later phases) -------------------------
JUDGE0_URL = env("JUDGE0_URL", "http://127.0.0.1:2358")
JUDGE0_AUTH_TOKEN = env("JUDGE0_AUTH_TOKEN")
# false = run without cgroups (Docker Desktop / WSL2 cgroup v2): Python, C, C++ only
JUDGE0_CGROUPS = env_bool("JUDGE0_CGROUPS", False)
JUDGE0_HTTP_TIMEOUT_S = float(env("JUDGE0_HTTP_TIMEOUT_S", "15"))
JUDGE0_POLL_TIMEOUT_S = float(env("JUDGE0_POLL_TIMEOUT_S", "60"))
PLAGIARISM_FLAG_AT = float(env("PLAGIARISM_FLAG_AT", "0.85"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
