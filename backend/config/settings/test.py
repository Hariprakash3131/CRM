"""Used by pytest. Still MySQL (CI runs a MySQL 8 service); tests connect as crm_migrate
because creating the test database needs CREATE/DROP, which crm_app does not have."""

from .dev import *  # noqa: F403

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Throttling is tested explicitly; keep it out of the way elsewhere.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        "public_read": "10000/min",
        "public_apply": "10000/min",
        "public_chat": "10000/min",
        "portal_test": "10000/min",
        "user": "100000/min",
        "anon": "100000/min",
        "auth": "100000/min",
    },
}

# Test files go to a throw-away folder, not the dev media folder.
import tempfile  # noqa: E402

LOCAL_BLOB_ROOT = tempfile.mkdtemp(prefix="crm-test-blobs-")
