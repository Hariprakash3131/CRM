"""Public career page, apply form and job feeds (no login). Company comes from the URL slug.

Only published (Open) jobs of active companies are visible. Responses use the public
serializers, which list their fields explicitly (no salary, owner, client or scoring setup).
"""

from __future__ import annotations

from django.db.models import Q
from django.http import Http404, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.jobs import serializers as s
from apps.jobs.models import Job, JobFeed
from apps.jobs.services import feeds
from apps.jobs.services.applications import ApplicationError, Consent, CvUpload, submit_application
from apps.platform.models import Company
from apps.platform.services.audit import client_ip
from common.exceptions import APIError
from common.statuses import JobStatus


def public_company(slug: str) -> Company:
    company = Company.objects.filter(slug=slug, is_active=True, is_platform=False).first()
    if company is None:
        raise Http404
    return company


def published(company):
    return (
        Job.objects.filter(company=company, status=JobStatus.OPEN, published_at__isnull=False)
        .select_related("company")
        .prefetch_related("rounds")
        .order_by("-published_at", "-id")
    )


class PublicMixin:
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_read"


@extend_schema(
    tags=["public"],
    summary="Career page: open jobs of a company",
    parameters=[
        OpenApiParameter("search", str, required=False, description="Title or skill"),
        OpenApiParameter("location", str, required=False),
        OpenApiParameter("work_mode", str, required=False, enum=["onsite", "remote", "hybrid"]),
    ],
)
class PublicJobListView(PublicMixin, generics.ListAPIView):
    serializer_class = s.PublicJobSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Job.objects.none()
        qs = published(public_company(self.kwargs["company"]))
        p = self.request.query_params
        if p.get("search"):
            term = p["search"].strip()[:80]
            qs = qs.filter(Q(title__icontains=term) | Q(skills__icontains=term))
        if p.get("location"):
            qs = qs.filter(location__icontains=p["location"].strip()[:80])
        if p.get("work_mode"):
            qs = qs.filter(work_mode=p["work_mode"])
        return qs


@extend_schema(tags=["public"], summary="Public job detail")
class PublicJobDetailView(PublicMixin, generics.RetrieveAPIView):
    serializer_class = s.PublicJobSerializer
    lookup_field = "slug"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Job.objects.none()
        return published(public_company(self.kwargs["company"]))


class PublicApplyView(PublicMixin, APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "public_apply"

    @extend_schema(
        tags=["public"],
        summary="Apply for a job (multipart form with CV)",
        description=(
            "Duplicate check by email and phone: an applicant who already exists is linked to "
            "their profile. Applying twice for the same job answers 409 `already_applied`. "
            "An acknowledgement email is queued."
        ),
        request={"multipart/form-data": s.ApplySerializer},
        responses={201: s.ApplyResponseSerializer},
    )
    def post(self, request, company: str, slug: str):
        org = public_company(company)
        job = published(org).filter(slug=slug).first()
        if job is None:
            raise APIError("job_closed", "This job is not open for applications.", 404)
        data = s.ApplySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        cv_file = v["cv"]
        try:
            outcome = submit_application(
                org,
                job,
                full_name=v["full_name"],
                email=v["email"],
                phone=v["phone"],
                cv=CvUpload(cv_file.read(), cv_file.name),
                consent=Consent(
                    basis="applicant_form",
                    ip=client_ip(request),
                    user_agent=request.META.get("HTTP_USER_AGENT", ""),
                ),
                source_code=v.get("source") or None,
                default_source="referral" if v.get("referred_by") else "career-page",
                referred_by=v.get("referred_by", ""),
            )
        except ApplicationError as exc:
            if exc.code in ("cv_type", "cv_too_large", "phone_invalid", "email_required"):
                field = "cv" if exc.code.startswith("cv") else exc.code.split("_")[0]
                raise serializers.ValidationError({field: [str(exc)]}) from exc
            raise APIError(exc.code, str(exc), exc.status) from exc
        return Response(
            {
                "reference": outcome.reference,
                "status": "received",
                "message": "Thank you. We have emailed you a confirmation.",
            },
            status=status.HTTP_201_CREATED,
        )


FEED_PARAM = OpenApiParameter(
    "feed", str, required=False, description="Feed token (counts applications for that portal)"
)


def _feed(company, token: str | None) -> JobFeed | None:
    if not token:
        return None
    feed = JobFeed.objects.filter(company=company, token=token, is_active=True).first()
    if feed is None:
        raise Http404
    return feed


class PublicFeedXmlView(PublicMixin, APIView):
    @extend_schema(
        tags=["public"],
        summary="Job feed for portals (XML)",
        parameters=[FEED_PARAM],
        responses={(200, "application/xml"): OpenApiTypes.STR},
    )
    def get(self, request, company: str):
        org = public_company(company)
        body = feeds.build_xml(org, _feed(org, request.query_params.get("feed")))
        return HttpResponse(body, content_type="application/xml; charset=utf-8")


class PublicFeedJsonView(PublicMixin, APIView):
    @extend_schema(
        tags=["public"],
        summary="Job feed for portals (JSON)",
        parameters=[FEED_PARAM],
        responses=inline_serializer(
            "PublicJobFeed",
            {
                "company": serializers.CharField(),
                "jobs": serializers.ListField(child=serializers.DictField()),
            },
        ),
    )
    def get(self, request, company: str):
        org = public_company(company)
        return Response(feeds.build_json(org, _feed(org, request.query_params.get("feed"))))
