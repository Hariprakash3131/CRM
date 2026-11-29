"""Dev / test stand-in for Azure Blob SAS URLs: PUT uploads and GET downloads on a signed,
short-lived URL made by common.storage.upload_url / download_url. Not used when Azure Blob is
configured (the browser talks to Azure directly)."""

from __future__ import annotations

from django.conf import settings
from django.core import signing
from django.http import FileResponse, Http404
from drf_spectacular.utils import extend_schema
from rest_framework.parsers import BaseParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.exceptions import APIError
from common.storage import _local_path, azure_configured, check_local_token, put_file


class RawParser(BaseParser):
    media_type = "*/*"

    def parse(self, stream, media_type=None, parser_context=None):
        return stream.read(settings.UPLOAD_MAX_BYTES + 1)


class LocalFileView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [RawParser]

    def _token(self, token: str, op: str) -> dict:
        if azure_configured():
            raise Http404
        try:
            return check_local_token(token, op)
        except signing.SignatureExpired as exc:
            raise APIError("url_expired", "This upload link has expired.", 403) from exc
        except signing.BadSignature as exc:
            raise Http404 from exc

    @extend_schema(exclude=True)
    def put(self, request, token: str):
        data = self._token(token, "put")
        body = request.data if isinstance(request.data, bytes) else b""
        if not body:
            raise APIError("empty_upload", "The upload is empty.")
        if len(body) > settings.UPLOAD_MAX_BYTES:
            raise APIError("too_large", "The file is too large.", 413)
        if data.get("ct") and request.content_type.split(";")[0] != data["ct"]:
            raise APIError("wrong_type", "Content-Type does not match the upload link.")
        put_file(data["p"], body)
        return Response(status=201)

    @extend_schema(exclude=True)
    def get(self, request, token: str):
        data = self._token(token, "get")
        path = _local_path(data["p"])
        if not path.exists():
            raise Http404
        return FileResponse(open(path, "rb"))  # noqa: SIM115 - FileResponse closes it
