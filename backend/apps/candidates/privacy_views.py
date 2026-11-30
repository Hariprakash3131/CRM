"""Privacy API: candidates download / delete their data (portal); HR decides deletions."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.candidates import serializers as s
from apps.candidates.models import Candidate, DataRequest
from apps.candidates.services import privacy
from apps.platform.services.audit import log_event
from common.exceptions import APIError
from common.pagination import StandardPagination
from common.permissions import IsCandidateUser
from common.storage import download_url
from common.viewsets import BaseCompanyReadOnlyViewSet


def _err(exc: privacy.PrivacyError) -> APIError:
    return APIError(exc.code, str(exc), exc.status)


class PortalPrivacyMixin:
    permission_classes = [IsAuthenticated, IsCandidateUser]

    def me(self, request) -> Candidate:
        cand = Candidate.objects.filter(company_id=request.company.pk, user=request.user).first()
        if cand is None:
            raise APIError("not_found", "No candidate profile for this account.", 404)
        return cand


@extend_schema(tags=["portal-privacy"])
class PortalDataRequestsView(PortalPrivacyMixin, APIView):
    @extend_schema(summary="My data requests", responses=s.DataRequestSerializer(many=True))
    def get(self, request):
        qs = DataRequest.objects.filter(candidate=self.me(request)).order_by("-created_at")
        pager = StandardPagination()
        page = pager.paginate_queryset(qs, request, view=self)
        return pager.get_paginated_response(s.DataRequestSerializer(page, many=True).data)


@extend_schema(tags=["portal-privacy"])
class PortalDataExportView(PortalPrivacyMixin, APIView):
    @extend_schema(
        summary="Prepare a download of all my data (emailed when ready)",
        request=None,
        responses={202: s.DataRequestSerializer},
    )
    def post(self, request):
        try:
            req = privacy.request_export(self.me(request), request=request)
        except privacy.PrivacyError as exc:
            raise _err(exc) from exc
        req.refresh_from_db()
        return Response(s.DataRequestSerializer(req).data, status=202)


@extend_schema(tags=["portal-privacy"])
class PortalDataDownloadView(PortalPrivacyMixin, APIView):
    @extend_schema(
        summary="Download link for a finished export (audit logged)", responses={200: dict}
    )
    def get(self, request, pk: int):
        req = DataRequest.objects.filter(
            candidate=self.me(request), pk=pk, kind=DataRequest.Kind.EXPORT
        ).first()
        if req is None or req.status != DataRequest.Status.DONE or not req.file_path:
            raise APIError("not_ready", "The export is not ready (or has expired).", 404)
        log_event(
            company=request.company,
            actor=request.user,
            action="data.export_download",
            obj=req,
            request=request,
        )
        return Response({"url": download_url(req.file_path), "expires_in": 300})


@extend_schema(tags=["portal-privacy"])
class PortalDataDeletionView(PortalPrivacyMixin, APIView):
    @extend_schema(
        summary="Ask the company to delete my data",
        request=s.DeletionRequestSerializer,
        responses={201: s.DataRequestSerializer},
    )
    def post(self, request):
        ser = s.DeletionRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            req = privacy.request_deletion(
                self.me(request), request=request, reason=ser.validated_data["reason"]
            )
        except privacy.PrivacyError as exc:
            raise _err(exc) from exc
        return Response(s.DataRequestSerializer(req).data, status=201)


@extend_schema(tags=["privacy"])
class DataRequestViewSet(BaseCompanyReadOnlyViewSet):
    """Staff queue of data requests; deletions need candidates.delete (HR / Admin)."""

    queryset = DataRequest.objects.select_related("candidate").order_by("-created_at", "-id")
    serializer_class = s.DataRequestSerializer
    module = "candidates"
    action_permissions = {"decide": "delete", "list": "read", "retrieve": "read"}
    scope_owner_field = "candidate__owner"

    @extend_schema(
        summary="Approve (anonymise now) or refuse with a reason",
        request=s.DecisionSerializer,
        responses=s.DataRequestSerializer,
    )
    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        ser = s.DecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            req = privacy.decide_deletion(
                self.get_object(), actor=request.user, request=request, **ser.validated_data
            )
        except privacy.PrivacyError as exc:
            raise _err(exc) from exc
        return Response(s.DataRequestSerializer(req).data)
