import base64
import hashlib

from .base import *  # noqa: F403
from .base import SECRET_KEY, env, env_list

DEBUG = True
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,api")
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
)

# Dev only: derive encryption/hash keys from SECRET_KEY when not set. Staging/prod require them.
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEYS") or [
    base64.urlsafe_b64encode(hashlib.sha256(f"{SECRET_KEY}:field".encode()).digest()).decode()
]
FIELD_HASH_KEY = env("FIELD_HASH_KEY") or hashlib.sha256(f"{SECRET_KEY}:hash".encode()).hexdigest()
