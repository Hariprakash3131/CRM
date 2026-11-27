"""Standard error format: {"code": "...", "message": "...", "fields": {...}?} (CLAUDE.md)."""

from __future__ import annotations

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler


class APIError(exceptions.APIException):
    """Raise with a stable machine code: raise APIError("otp_expired", "The code has expired.")."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, code: str, message: str, status_code: int | None = None):
        super().__init__(detail=message, code=code)
        self.error_code = code
        if status_code:
            self.status_code = status_code


def _first_message(detail) -> str:
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict) and detail:
        return _first_message(next(iter(detail.values())))
    return str(detail)


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, APIError):
        body = {"code": exc.error_code, "message": str(exc.detail)}
    elif isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        if isinstance(detail, dict):
            non_field = detail.get("non_field_errors")
            fields = {k: v for k, v in detail.items() if k != "non_field_errors"}
            body = {
                "code": "validation_error",
                "message": _first_message(non_field) if non_field else "Please correct the errors.",
            }
            if fields:
                body["fields"] = fields
        else:
            body = {"code": "validation_error", "message": _first_message(detail)}
    else:
        codes = exc.get_codes() if hasattr(exc, "get_codes") else None
        code = codes if isinstance(codes, str) else getattr(exc, "default_code", "error")
        body = {"code": code, "message": _first_message(getattr(exc, "detail", str(exc)))}

    response.data = body
    return response
