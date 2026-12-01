"""M7 API (build guide Part D · M7): clients, job requests, sharing, client portal, HR feedback,
Hire Confidence, offers, onboarding, joining; candidate portal offers + documents."""

from __future__ import annotations

import uuid

from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.candidates.services.blind import hidden_ids
from apps.hiring import serializers as s
from apps.hiring.models import (
    CandidateShare,
    Client,
    ClientUser,
    HireConfidenceReport,
    HRFeedback,
    JobRequest,
    Joining,
    Offer,
    OfferTemplate,
    OnboardingDocument,
)
from apps.hiring.services import clients as client_svc
from apps.hiring.services import hr as hr_svc
from apps.hiring.services import offers as offer_svc
from apps.hiring.services.clients import HiringError
from apps.interviews.models import Interview, InterviewKind
from apps.jobs.models import Application, Job
from apps.jobs.serializers import JobSerializer
from apps.jobs.services import jobs as job_service
from apps.platform.services.audit import log_event
from common.audit import AuditMixin
from common.exceptions import APIError
from common.pagination import paged
from common.permissions import HasModulePermission, IsCandidateUser, IsClientUser, IsStaffUser
from common.storage import download_url, upload_url
from common.viewsets import BaseCompanyReadOnlyViewSet, BaseCompanyViewSet

STAFF = [IsAuthenticated, IsStaffUser, HasModulePermission]
CLIENT = [IsAuthenticated, IsClientUser, HasModulePermission]


def err(exc: HiringError) -> APIError:
    return APIError(exc.code, str(exc), exc.status)


def staff_application(request, pk, module="candidates", action="read") -> Application:
    from apps.platform.services.permissions import get_scopes

    scopes = get_scopes(request.user, module, action)
    qs = Application.objects.filter(company_id=request.company.pk).select_related(
        "job__company", "candidate", "job__client"
    )
    if "all" not in scopes:
        cond = Q(pk__in=[])
        if "own" in scopes:
            cond |= Q(owner=request.user)
        if "team" in scopes and request.user.team_id:
            cond |= Q(team_id=request.user.team_id)
        qs = qs.filter(cond)
    app = qs.filter(pk=pk).first()
    if app is None:
        raise APIError("not_found", "Application not found.", 404)
    return app


# ================================================================== staff: clients


@extend_schema(tags=["clients"])
class ClientViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Client.objects.order_by("name")
    serializer_class = s.ClientSerializer
    scope_owner_field = "owner"
    audit_object_type = "client"

    @property
    def module(self):
        return "jobs" if self.request.method in ("GET", "HEAD", "OPTIONS") else "settings"

    @property
    def action_permissions(self):
        users_action = "update" if self.request.method == "POST" else "read"
        return {"users": users_action}

    def filter_by_scope(self, qs):
        return qs

    def perform_create(self, serializer):
        serializer.save(company=self.get_company(), owner=self.request.user)
        self._log("create", serializer.instance, {"name": serializer.instance.name})

    @extend_schema(methods=["GET"], responses=s.ClientUserSerializer(many=True))
    @extend_schema(
        methods=["POST"],
        request=s.ClientUserCreateSerializer,
        responses={201: s.ClientUserSerializer},
    )
    @action(detail=True, methods=["get", "post"])
    def users(self, request, pk=None):
        client = self.get_object()
        if request.method == "POST":
            ser = s.ClientUserCreateSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            try:
                u = client_svc.add_client_user(client, actor=request.user, **ser.validated_data)
            except HiringError as exc:
                raise err(exc) from exc
            return Response(
                {"id": u.pk, "email": u.email, "full_name": u.full_name, "is_active": u.is_active},
                status=201,
            )
        users = [
            link.user for link in ClientUser.objects.filter(client=client).select_related("user")
        ]
        return Response(
            [
                {"id": u.pk, "email": u.email, "full_name": u.full_name, "is_active": u.is_active}
                for u in users
            ]
        )


@extend_schema(tags=["clients"])
class JobRequestViewSet(BaseCompanyReadOnlyViewSet):
    queryset = JobRequest.objects.select_related("client").order_by("-created_at", "-id")
    serializer_class = s.ClientJobRequestSerializer
    module = "jobs"
    action_permissions = {"convert": "create", "reject": "create"}

    def filter_by_scope(self, qs):
        return qs

    @extend_schema(
        summary="Turn the request into a draft job", request=None, responses=JobSerializer
    )
    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        try:
            job = client_svc.convert_request(self.get_object(), actor=request.user)
        except HiringError as exc:
            raise err(exc) from exc
        return Response(JobSerializer(job, context={"request": request}).data, status=201)


@extend_schema(tags=["clients"])
class ShareView(APIView):
    permission_classes = STAFF
    module = "candidates"
    permission_action = "update"

    @extend_schema(
        summary="Share a candidate with the job's client",
        request=s.ShareSerializer,
        responses={201: s.ShareResultSerializer},
    )
    def post(self, request, pk: int):
        app = staff_application(request, pk, "candidates", "update")
        ser = s.ShareSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            obj = client_svc.share(app, actor=request.user, note=ser.validated_data["note"])
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.ShareResultSerializer(obj).data, status=201)


# ================================================================== staff: HR stage


@extend_schema(tags=["hr"], parameters=[OpenApiParameter("application", int, required=False)])
class HRFeedbackViewSet(mixins.CreateModelMixin, BaseCompanyReadOnlyViewSet):
    """HR decision with a required reason (brief §6.3). The only way to Selected."""

    queryset = HRFeedback.objects.select_related("decided_by").order_by("-created_at", "-id")
    serializer_class = s.HRFeedbackSerializer
    module = "interviews"
    action_permissions = {"create": "approve", "list": "read", "retrieve": "read"}
    scope_owner_field = "application__owner"

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("application"):
            qs = qs.filter(application_id=self.request.query_params["application"])
        return qs

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        try:
            fb = hr_svc.hr_feedback(
                v["application"],
                decision=v["decision"],
                reason=v["reason"],
                notes=v.get("notes", ""),
                interview=v.get("interview"),
                actor=request.user,
                request=request,
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.HRFeedbackSerializer(fb).data, status=201)


@extend_schema(tags=["hr"])
class HireConfidenceView(APIView):
    permission_classes = STAFF
    module = "interviews"
    permission_action = "read"

    @extend_schema(
        summary="Hire Confidence (AI) for a candidate's application, with PDF link",
        parameters=[
            OpenApiParameter("application", int, required=True),
            OpenApiParameter("refresh", bool, required=False),
        ],
        responses={200: dict},
    )
    def get(self, request, pk: int):
        app = staff_application(
            request, request.query_params.get("application") or 0, "interviews", "read"
        )
        if app.candidate_id != int(pk):
            raise APIError("not_found", "Application not found.", 404)
        report = (
            None
            if request.query_params.get("refresh") in ("1", "true")
            else HireConfidenceReport.objects.filter(application=app).order_by("-id").first()
        )
        if report is None:
            report = hr_svc.hire_confidence(app, actor=request.user)
        log_event(
            company=request.company,
            actor=request.user,
            action="hire_confidence.view",
            obj=report,
            request=request,
        )
        return Response(
            {
                **s.HireConfidenceSerializer(report).data,
                "rounds": hr_svc.round_summary(app),
                "pdf_url": download_url(report.pdf_path) if report.pdf_path else None,
            }
        )


@extend_schema(tags=["hr"])
class MeetingLinkView(APIView):
    permission_classes = STAFF
    module = "interviews"
    permission_action = "update"

    @extend_schema(
        summary="Set the Teams / Meet link of a human interview (if no calendar "
        "integration made one)",
        request=s.MeetingLinkSerializer,
        responses={200: dict},
    )
    def post(self, request, pk: int):
        itv = Interview.objects.filter(
            company_id=request.company.pk, pk=pk, kind=InterviewKind.HUMAN
        ).first()
        if itv is None:
            raise APIError("not_found", "Interview not found.", 404)
        ser = s.MeetingLinkSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        itv.meeting_link = ser.validated_data["url"]
        itv.save(update_fields=["meeting_link", "updated_at"])
        log_event(
            company=request.company,
            actor=request.user,
            action="interview.meeting_link",
            obj=itv,
            request=request,
        )
        return Response({"id": itv.pk, "meeting_link": itv.meeting_link})


# ================================================================== staff: offers


@extend_schema(tags=["offers"])
class OfferTemplateViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = OfferTemplate.objects.order_by("name")
    serializer_class = s.OfferTemplateSerializer
    module = "offers"
    audit_object_type = "offer_template"

    def filter_by_scope(self, qs):
        return qs


@extend_schema(tags=["offers"], parameters=[OpenApiParameter("status", str, required=False)])
class OfferViewSet(AuditMixin, BaseCompanyViewSet):
    queryset = Offer.objects.select_related(
        "application__candidate", "application__job__company", "template"
    ).order_by("-created_at", "-id")
    serializer_class = s.OfferSerializer
    module = "offers"
    scope_owner_field = "application__owner"
    audit_object_type = "offer"
    audit_exclude_fields = {"ctc", "breakup"}  # salary stays out of the audit log
    http_method_names = ["get", "post", "patch", "head", "options"]
    action_permissions = {
        "submit": "update",
        "approve": "approve",
        "send": "update",
        "withdraw": "update",
        "next_best": "read",
        "pdf": "read",
    }

    def filter_queryset(self, qs):
        qs = super().filter_queryset(qs)
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = dict(ser.validated_data)
        app = v.pop("application")
        try:
            offer = offer_svc.create(app, actor=request.user, **v)
        except HiringError as exc:
            raise err(exc) from exc
        self._log("create", offer, {"designation": offer.designation})
        return Response(
            s.OfferSerializer(offer, context=self.get_serializer_context()).data, status=201
        )

    def perform_update(self, serializer):
        if serializer.instance.status not in offer_svc.EDITABLE:
            raise APIError("offer_locked", "Only draft offers can be edited.", 409)
        super().perform_update(serializer)

    def _do(self, fn, request, **kw):
        try:
            offer = fn(self.get_object(), actor=request.user, request=request, **kw)
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.OfferSerializer(offer, context=self.get_serializer_context()).data)

    @extend_schema(
        summary="Send for HR Manager approval", request=None, responses=s.OfferSerializer
    )
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._do(offer_svc.submit, request)

    @extend_schema(
        summary="Approve (offers.approve: HR Manager)", request=None, responses=s.OfferSerializer
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._do(offer_svc.approve, request)

    @extend_schema(
        summary="Send to the candidate (PDF, validity starts)",
        request=None,
        responses=s.OfferSerializer,
    )
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        return self._do(offer_svc.send, request)

    @extend_schema(
        summary="Withdraw with a reason", request=s.ReasonSerializer, responses=s.OfferSerializer
    )
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        ser = s.ReasonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return self._do(offer_svc.withdraw, request, reason=ser.validated_data["reason"])

    @extend_schema(summary="Next-best candidates for the same job", responses={200: dict})
    @action(detail=True, methods=["get"], url_path="next-best")
    def next_best(self, request, pk=None):
        return Response(hr_svc.next_best(self.get_object().application))

    @extend_schema(summary="Offer letter PDF (short-lived link)", responses={200: dict})
    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        offer = self.get_object()
        if not offer.pdf_path:
            raise APIError("no_pdf", "The PDF is made when the offer is sent.", 404)
        return Response({"url": download_url(offer.pdf_path), "expires_in": 300})


# ================================================================== staff: onboarding


@extend_schema(tags=["onboarding"])
class OnboardingDocumentsView(APIView):
    permission_classes = STAFF
    module = "onboarding"
    permission_action = "read"

    @extend_schema(
        summary="Onboarding checklist of an application", responses=s.DocumentSerializer(many=True)
    )
    def get(self, request, application_id: int):
        app = staff_application(request, application_id, "onboarding", "read")
        docs = app.onboarding_documents.order_by("id")
        return Response(s.DocumentSerializer(docs, many=True).data)


@extend_schema(tags=["onboarding"])
class OnboardingDocumentViewSet(viewsets.GenericViewSet):
    queryset = OnboardingDocument.objects.select_related("application")
    permission_classes = STAFF
    module = "onboarding"
    action_permissions = {"verify": "approve", "file": "read"}
    serializer_class = s.DocumentSerializer

    def get_object(self):
        from apps.platform.services.permissions import get_scopes

        scopes = get_scopes(self.request.user, "onboarding", self.action_permissions[self.action])
        qs = self.queryset.filter(company_id=self.request.company.pk)
        if "all" not in scopes:
            qs = qs.filter(application__owner=self.request.user)
        doc = qs.filter(pk=self.kwargs["pk"]).first()
        if doc is None:
            raise APIError("not_found", "Document not found.", 404)
        return doc

    @extend_schema(
        summary="Verified / Rejected with a reason",
        request=s.VerifySerializer,
        responses=s.DocumentSerializer,
    )
    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        ser = s.VerifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            doc = offer_svc.verify(
                self.get_object(),
                approve=ser.validated_data["decision"] == "verified",
                reason=ser.validated_data["reason"],
                actor=request.user,
                request=request,
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.DocumentSerializer(doc).data)

    @extend_schema(
        summary="Short-lived link to the uploaded file (audit logged)", responses={200: dict}
    )
    @action(detail=True, methods=["get"])
    def file(self, request, pk=None):
        doc = self.get_object()
        if not doc.path:
            raise APIError("not_uploaded", "Nothing uploaded yet.", 404)
        log_event(
            company=request.company,
            actor=request.user,
            action="document.view",
            obj=doc,
            request=request,
        )
        return Response({"url": download_url(doc.path), "expires_in": 300})


@extend_schema(tags=["onboarding"])
class JoiningViewSet(BaseCompanyReadOnlyViewSet):
    queryset = Joining.objects.select_related("application__candidate").order_by("joining_date")
    serializer_class = s.JoiningSerializer
    module = "onboarding"
    scope_owner_field = "application__owner"


class JoiningUpdateView(APIView):
    """POST /joinings/{id} (build guide)."""

    permission_classes = STAFF
    module = "onboarding"

    @property
    def permission_action(self):
        return "read" if self.request.method == "GET" else "update"

    def _joining(self, request, pk, action) -> Joining:
        j = (
            Joining.objects.filter(company_id=request.company.pk, pk=pk)
            .select_related("application__candidate")
            .first()
        )
        if j is None:
            raise APIError("not_found", "Joining not found.", 404)
        staff_application(request, j.application_id, "onboarding", action)
        return j

    @extend_schema(tags=["onboarding"], responses=s.JoiningSerializer)
    def get(self, request, pk: int):
        return Response(s.JoiningSerializer(self._joining(request, pk, "read")).data)

    @extend_schema(
        tags=["onboarding"],
        summary="Confirm joining date, Joined or Not joined",
        request=s.JoiningUpdateSerializer,
        responses=s.JoiningSerializer,
    )
    def post(self, request, pk: int):
        app = self._joining(request, pk, "update")
        ser = s.JoiningUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            joining = offer_svc.update_joining(
                app, actor=request.user, request=request, **ser.validated_data
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.JoiningSerializer(joining).data)


# ================================================================== client portal


class ClientMixin:
    permission_classes = CLIENT

    def client(self, request) -> Client:
        c = client_svc.client_of(request.user)
        if c is None:
            raise APIError("no_client", "Your account is not linked to a client.", 403)
        return c


@extend_schema(tags=["client-portal"])
class ClientJobsView(ClientMixin, APIView):
    module = "jobs"
    permission_action = "read"

    @extend_schema(summary="My jobs", responses=JobSerializer(many=True))
    def get(self, request):
        jobs = Job.objects.filter(
            company_id=request.company.pk, client=self.client(request)
        ).annotate(application_count=Count("applications", distinct=True))
        return paged(
            self,
            request,
            jobs.select_related("company", "owner").order_by("-id"),
            lambda p: JobSerializer(p, many=True, context={"request": request}).data,
        )


@extend_schema(tags=["client-portal"])
class ClientJobApproveView(ClientMixin, APIView):
    module = "jobs"
    permission_action = "approve"

    @extend_schema(
        summary="Approve or send back my job",
        request=s.ClientJobDecisionSerializer,
        responses=JobSerializer,
    )
    def post(self, request, pk: int):
        job = Job.objects.filter(
            company_id=request.company.pk, client=self.client(request), pk=pk
        ).first()
        if job is None:
            raise APIError("not_found", "Job not found.", 404)
        ser = s.ClientJobDecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            job = job_service.decide(
                job,
                actor=request.user,
                request=request,
                approve=ser.validated_data["approve"],
                comment=ser.validated_data["comment"],
            )
        except job_service.JobStateError as exc:
            raise APIError(exc.code, str(exc), 409) from exc
        return Response(JobSerializer(job, context={"request": request}).data)


def _client_candidate(share: CandidateShare, hidden: set) -> dict:
    app = share.application
    cand = app.candidate
    screening = app.screening_results.order_by("-id").first()
    rounds = hr_svc.round_summary(app)
    return {
        "share_id": share.pk,
        "application": app.pk,
        "job": app.job_id,
        "job_title": app.job.title,
        "status": app.status,
        "shared_at": share.created_at,
        "note": share.note,
        "candidate": {
            "id": cand.pk,
            "name": f"Candidate #{cand.pk}" if cand.pk in hidden else cand.full_name,
            "current_title": cand.current_title,
            "total_exp_months": cand.total_exp_months,
            "skills": list(cand.skills.values_list("name", flat=True)),
            "highest_qualification": cand.highest_qualification,
        },
        "screening": (
            {
                "score": float(screening.score),
                "reason": screening.reason,
                "matched_skills": screening.matched_skills,
                "missing_skills": screening.missing_skills,
            }
            if screening
            else None
        ),
        "rounds": rounds,
        "feedback": list(
            share.feedback.order_by("created_at").values("decision", "comment", "created_at")
        ),
    }


@extend_schema(tags=["client-portal"])
class ClientCandidatesView(ClientMixin, APIView):
    module = "candidates"
    permission_action = "read"

    @extend_schema(
        summary="Candidates shared with me (no contact details, no salary)", responses={200: dict}
    )
    def get(self, request, pk: int | None = None):
        shares = (
            CandidateShare.objects.filter(
                company_id=request.company.pk, client=self.client(request)
            )
            .select_related("application__candidate", "application__job")
            .order_by("-created_at")
        )
        if pk is not None:
            shares = shares.filter(pk=pk)
            if not shares:
                raise APIError("not_found", "Candidate not found.", 404)
        hidden = hidden_ids(request.company, [x.application.candidate_id for x in shares])
        if pk is not None:
            return Response(_client_candidate(shares[0], hidden))
        return paged(
            self, request, list(shares), lambda page: [_client_candidate(x, hidden) for x in page]
        )


@extend_schema(tags=["client-portal"])
class ClientDecisionView(ClientMixin, APIView):
    module = "interviews"
    permission_action = "feedback"

    @extend_schema(
        summary="Approve / reject (comment required) / comment on a candidate",
        request=s.ClientDecisionSerializer,
        responses={201: dict},
    )
    def post(self, request, pk: int):
        share = (
            CandidateShare.objects.filter(
                company_id=request.company.pk, pk=pk, client=self.client(request)
            )
            .select_related("application__candidate")
            .first()
        )
        if share is None:
            raise APIError("not_found", "Candidate not found.", 404)
        ser = s.ClientDecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            fb = client_svc.client_decision(share, actor=request.user, **ser.validated_data)
        except HiringError as exc:
            raise err(exc) from exc
        return Response({"id": fb.pk, "decision": fb.decision, "comment": fb.comment}, status=201)


@extend_schema(tags=["client-portal"])
class ClientOffersView(ClientMixin, APIView):
    module = "offers"
    permission_action = "read"

    @extend_schema(
        summary="Offers for my jobs (no salary)", responses=s.OfferClientSerializer(many=True)
    )
    def get(self, request):
        offers = Offer.objects.filter(
            company_id=request.company.pk,
            application__job__client=self.client(request),
            status__in=["sent", "accepted", "declined", "expired"],
        )
        return paged(
            self,
            request,
            offers.select_related("application__candidate", "application__job").order_by("-id"),
            lambda p: s.OfferClientSerializer(p, many=True).data,
        )


@extend_schema(tags=["client-portal"])
class ClientJobRequestsView(ClientMixin, APIView):
    module = "jobs"

    @property
    def permission_action(self):
        return "read" if self.request.method == "GET" else "approve"

    @extend_schema(summary="My job requests", responses=s.ClientJobRequestSerializer(many=True))
    def get(self, request):
        qs = JobRequest.objects.filter(company_id=request.company.pk, client=self.client(request))
        return paged(
            self,
            request,
            qs.order_by("-created_at"),
            lambda p: s.ClientJobRequestSerializer(p, many=True).data,
        )

    @extend_schema(
        summary="Ask the agency for a new job",
        request=s.ClientJobRequestSerializer,
        responses={201: s.ClientJobRequestSerializer},
    )
    def post(self, request):
        ser = s.ClientJobRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        req = ser.save(
            company=request.company, client=self.client(request), requested_by=request.user
        )
        return Response(s.ClientJobRequestSerializer(req).data, status=201)


# ================================================================== candidate portal


class CandidateMixin:
    permission_classes = [IsAuthenticated, IsCandidateUser]

    def my_offer(self, request, pk) -> Offer:
        offer = (
            Offer.objects.filter(
                company_id=request.company.pk,
                pk=pk,
                application__candidate__user=request.user,
                status__in=["sent", "accepted", "declined", "expired"],
            )
            .select_related("application__job__company", "application__candidate")
            .first()
        )
        if offer is None:
            raise APIError("not_found", "Offer not found.", 404)
        return offer


@extend_schema(tags=["portal-offers"])
class PortalOffersView(CandidateMixin, APIView):
    @extend_schema(summary="My offers", responses=s.OfferPortalSerializer(many=True))
    def get(self, request, pk: int | None = None):
        if pk is not None:
            offer = self.my_offer(request, pk)
            return Response(
                {
                    **s.OfferPortalSerializer(offer).data,
                    "pdf_url": download_url(offer.pdf_path) if offer.pdf_path else None,
                }
            )
        offers = Offer.objects.filter(
            company_id=request.company.pk,
            application__candidate__user=request.user,
            status__in=["sent", "accepted", "declined", "expired"],
        )
        return paged(
            self,
            request,
            offers.select_related("application__job__company").order_by("-id"),
            lambda p: s.OfferPortalSerializer(p, many=True).data,
        )


@extend_schema(tags=["portal-offers"])
class PortalOfferCodeView(CandidateMixin, APIView):
    @extend_schema(summary="Email me the code to accept", request=None, responses={202: None})
    def post(self, request, pk: int):
        try:
            offer_svc.request_accept_code(self.my_offer(request, pk), request=request)
        except HiringError as exc:
            raise err(exc) from exc
        return Response(status=202)


@extend_schema(tags=["portal-offers"])
class PortalOfferAcceptView(CandidateMixin, APIView):
    @extend_schema(
        summary="Accept with the email code (time and IP saved)",
        request=s.AcceptSerializer,
        responses=s.OfferPortalSerializer,
    )
    def post(self, request, pk: int):
        ser = s.AcceptSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            offer = offer_svc.accept(
                self.my_offer(request, pk), code=ser.validated_data["code"], request=request
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.OfferPortalSerializer(offer).data)


@extend_schema(tags=["portal-offers"])
class PortalOfferDeclineView(CandidateMixin, APIView):
    @extend_schema(
        summary="Decline with a reason",
        request=s.ReasonSerializer,
        responses=s.OfferPortalSerializer,
    )
    def post(self, request, pk: int):
        ser = s.ReasonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            offer, _ = offer_svc.decline(
                self.my_offer(request, pk), reason=ser.validated_data["reason"], request=request
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.OfferPortalSerializer(offer).data)


@extend_schema(tags=["portal-onboarding"])
class PortalDocumentsView(CandidateMixin, APIView):
    def docs(self, request):
        return OnboardingDocument.objects.filter(
            company_id=request.company.pk, application__candidate__user=request.user
        ).order_by("id")

    @extend_schema(summary="My onboarding checklist", responses=s.DocumentSerializer(many=True))
    def get(self, request):
        return Response(s.DocumentSerializer(self.docs(request), many=True).data)

    @extend_schema(
        summary="Confirm an uploaded document (re-upload after rejection too)",
        request=s.DocConfirmSerializer,
        responses=s.DocumentSerializer,
    )
    def post(self, request):
        ser = s.DocConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        doc = self.docs(request).filter(pk=ser.validated_data["document"]).first()
        if doc is None:
            raise APIError("not_found", "Document not found.", 404)
        try:
            doc = offer_svc.confirm_upload(
                doc,
                path=ser.validated_data["path"],
                original_name=ser.validated_data["original_name"],
            )
        except HiringError as exc:
            raise err(exc) from exc
        return Response(s.DocumentSerializer(doc).data)


@extend_schema(tags=["portal-onboarding"])
class PortalDocumentUploadUrlView(CandidateMixin, APIView):
    @extend_schema(
        summary="Upload URL for one document",
        request=s.DocUploadUrlSerializer,
        responses={200: dict},
    )
    def post(self, request, pk: int):
        doc = OnboardingDocument.objects.filter(
            company_id=request.company.pk, pk=pk, application__candidate__user=request.user
        ).first()
        if doc is None:
            raise APIError("not_found", "Document not found.", 404)
        if doc.status == "verified":
            raise APIError("already_verified", "This document is already verified.", 409)
        ser = s.DocUploadUrlSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ct = ser.validated_data["content_type"]
        ext = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}[ct]
        path = (
            f"companies/{doc.company_id}/onboarding/{doc.application_id}/{doc.kind}-"
            f"{uuid.uuid4().hex}.{ext}"
        )
        return Response(upload_url(path, content_type=ct))


@extend_schema(tags=["client-portal"])
class ClientCandidateDetailView(ClientCandidatesView):
    @extend_schema(
        operation_id="client_candidate_detail",
        summary="One shared candidate",
        responses={200: dict},
    )
    def get(self, request, pk: int):
        return super().get(request, pk)


@extend_schema(tags=["portal-offers"])
class PortalOfferDetailView(PortalOffersView):
    @extend_schema(
        operation_id="portal_offer_detail",
        summary="My offer with the PDF link",
        responses=s.OfferPortalSerializer,
    )
    def get(self, request, pk: int):
        return super().get(request, pk)
