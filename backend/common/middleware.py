"""Security headers for every response (on top of Django's SecurityMiddleware).

The API serves JSON only, so its Content-Security-Policy allows nothing to load or frame it.
Swagger UI (/api/docs) needs its own scripts and keeps Django's defaults instead. API answers
are never cached by browsers or proxies (they carry personal data)."""

from __future__ import annotations

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_PREFIXES = ("/api/docs", "/api/schema", "/admin")


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        response.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
        )
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Cross-Origin-Resource-Policy", "same-site")
        if path.startswith("/api/") and not path.startswith(DOCS_PREFIXES):
            response.setdefault("Content-Security-Policy", API_CSP)
            response.setdefault("Cache-Control", "no-store")
        return response
