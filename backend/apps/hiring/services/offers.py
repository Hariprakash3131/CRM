"""Offer letter and onboarding (brief §6.4). The server owns the state machine (rule 6):

draft → pending approval → approved (HR Manager: offers.approve) → sent (valid N days,
reminder on day `offer.reminder_day`) → accepted (email OTP; time + IP saved) | declined (reason
→ next-best suggestion) | expired (after the validity) ; withdrawn by HR before acceptance.
Acceptance opens the onboarding checklist and the joining record.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.candidates.models import TimelineEvent
from apps.candidates.services.status import change_status
from apps.hiring.models import (
    DocumentKind,
    DocumentStatus,
    Joining,
    Offer,
    OnboardingDocument,
)
from apps.hiring.services.clients import HiringError
from apps.hiring.services.hr import next_best
from apps.hiring.services.pdf import inr, render_html, to_pdf
from apps.platform.messaging import send_message
from apps.platform.messaging.service import TemplateNotFound
from apps.platform.models import OtpPurpose
from apps.platform.services.audit import client_ip, log_event
from apps.platform.services.company_settings import get_setting
from apps.platform.services.notifications import notify
from common.statuses import CandidateStatus, OfferStatus
from common.storage import put_file

OS = OfferStatus
EDITABLE = {OS.DRAFT}
OPEN = {OS.DRAFT, OS.PENDING_APPROVAL, OS.APPROVED, OS.SENT}


def _event(offer, kind, title, payload=None, actor=None):
    app = offer.application
    TimelineEvent.objects.create(
        company_id=offer.company_id,
        candidate_id=app.candidate_id,
        application=app,
        kind=kind,
        title=title,
        payload={"offer_id": offer.pk, **(payload or {})},
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )


def _message(offer, code: str, **extra):
    app = offer.application
    cand = app.candidate
    context = {
        "name": cand.full_name,
        "job_title": app.job.title,
        "designation": offer.designation,
        "valid_until": (
            timezone.localtime(offer.valid_until).strftime("%d %b %Y") if offer.valid_until else ""
        ),
        "portal_url": f"{settings.CAREER_SITE_URL}/portal/offers/{offer.pk}",
        **extra,
    }
    try:
        send_message(
            app.job.company,
            channel="email",
            to=cand.email,
            template_code=code,
            context=context,
            related=offer,
        )
    except TemplateNotFound:
        pass


# ------------------------------------------------------------------ create / edit


@transaction.atomic
def create(application, *, actor, **fields) -> Offer:
    if application.status != CandidateStatus.SELECTED:
        raise HiringError("not_selected", "Make an offer after HR has selected the candidate.", 409)
    if Offer.objects.filter(application=application, status__in=OPEN | {OS.ACCEPTED}).exists():
        raise HiringError("offer_exists", "This candidate already has an open offer.", 409)
    if fields.get("ctc") is None or int(fields["ctc"]) <= 0:
        raise HiringError("ctc_required", "Enter the CTC in rupees per year.")
    return Offer.objects.create(
        company_id=application.company_id,
        application=application,
        created_by=actor,
        status=OS.DRAFT,
        **fields,
    )


def _move(offer, allowed: set, to: str, *, actor, action: str, reason: str = "", request=None):
    if offer.status not in allowed:
        raise HiringError(
            "invalid_transition",
            f"An offer that is {OS(offer.status).label.lower()} cannot be {action}.",
            409,
        )
    before, offer.status = offer.status, to
    log_event(
        company=offer.company_id,
        actor=actor,
        action=f"offer.{action}",
        obj=offer,
        changes={"status": [before, to]},
        reason=reason,
        request=request,
    )


def _lock(offer) -> Offer:
    return (
        Offer.objects.select_for_update()
        .select_related("application__job__company", "application__candidate", "template")
        .get(pk=offer.pk)
    )


@transaction.atomic
def submit(offer, *, actor, request=None) -> Offer:
    offer = _lock(offer)
    _move(offer, {OS.DRAFT}, OS.PENDING_APPROVAL, actor=actor, action="submitted", request=request)
    offer.save()
    return offer


# ------------------------------------------------------------------ PDF


DEFAULT_LETTER = """<h1>Offer of employment</h1>
<p class="muted">{{ company }} · {{ today }}</p>
<p>Dear {{ name }},</p>
<p>We are pleased to offer you the position of <b>{{ designation }}</b> at {{ company }},
based in {{ location }}, with a joining date of {{ joining_date }}.</p>
<h2>Compensation</h2>
<p>Annual CTC: <b>₹ {{ ctc }}</b></p>
{% if breakup %}<table><tr><th>Component</th><th>₹ per year</th></tr>
{% for row in breakup %}<tr><td>{{ row.0 }}</td><td>{{ row.1 }}</td></tr>{% endfor %}
</table>{% endif %}
<h2>Terms</h2>
<p>Probation: {{ probation }} months. {{ terms }}</p>
<p>This offer is valid until {{ valid_until }}. Accept it in the candidate portal with the
one-time code sent to your email.</p>
"""


def render_pdf(offer) -> str:
    app = offer.application
    body = offer.template.body if offer.template_id else DEFAULT_LETTER
    breakup = offer.breakup or {}
    html = render_html(
        body,
        {
            "company": app.job.company.name,
            "today": timezone.localdate().strftime("%d %b %Y"),
            "name": app.candidate.full_name,
            "designation": offer.designation,
            "location": offer.location,
            "joining_date": offer.joining_date.strftime("%d %b %Y"),
            "ctc": inr(offer.ctc),
            "breakup": [(k, inr(v)) for k, v in breakup.items()],
            "probation": offer.probation_months,
            "terms": offer.terms,
            "valid_until": (
                timezone.localtime(offer.valid_until).strftime("%d %b %Y")
                if offer.valid_until
                else "the date in your email"
            ),
        },
    )
    path = f"companies/{offer.company_id}/offers/{offer.pk}-{uuid.uuid4().hex}.pdf"
    put_file(path, to_pdf(html))
    return path


@transaction.atomic
def approve(offer, *, actor, request=None) -> Offer:
    offer = _lock(offer)
    _move(
        offer, {OS.PENDING_APPROVAL}, OS.APPROVED, actor=actor, action="approved", request=request
    )
    offer.approved_by, offer.approved_at = actor, timezone.now()
    offer.save()
    _event(offer, "offer_approved", f"Offer approved by {actor.full_name}", actor=actor)
    return offer


@transaction.atomic
def send(offer, *, actor, request=None) -> Offer:
    offer = _lock(offer)
    _move(offer, {OS.APPROVED}, OS.SENT, actor=actor, action="sent", request=request)
    days = (
        offer.template.validity_days
        if offer.template_id
        else int(get_setting(offer.application.job.company, "offer.validity_days"))
    )
    offer.sent_at = timezone.now()
    offer.valid_until = offer.sent_at + timedelta(days=days)
    offer.pdf_path = render_pdf(offer)
    offer.save()
    change_status(offer.application, CandidateStatus.OFFER_SENT, actor=actor)
    _event(offer, "offer_sent", f"Offer sent ({offer.designation}), valid {days} days", actor=actor)
    pk = offer.pk
    transaction.on_commit(lambda: _message(Offer.objects.get(pk=pk), "offer_sent"))
    return offer


@transaction.atomic
def withdraw(offer, *, actor, reason: str, request=None) -> Offer:
    if not (reason or "").strip():
        raise HiringError("reason_required", "Write why the offer is withdrawn.")
    offer = _lock(offer)
    _move(
        offer, OPEN, OS.WITHDRAWN, actor=actor, action="withdrawn", reason=reason, request=request
    )
    offer.save()
    return offer


# ------------------------------------------------------------------ candidate


def request_accept_code(offer, *, request=None) -> None:
    from apps.platform.services.auth import request_otp

    _check_open_for_candidate(offer)
    cand = offer.application.candidate
    request_otp(
        company_slug=offer.application.job.company.slug,
        email=cand.email,
        user_type="candidate",
        purpose=OtpPurpose.OFFER_ACCEPT,
        request=request,
    )


def _check_open_for_candidate(offer) -> None:
    if offer.status != OS.SENT:
        raise HiringError("not_open", "This offer cannot be answered.", 409)
    if offer.valid_until and timezone.now() > offer.valid_until:
        expire(offer)
        raise HiringError("offer_expired", "This offer has expired.", 409)


def accept(offer, *, code: str, request=None) -> Offer:
    from apps.platform.services.auth import verify_otp

    offer = Offer.objects.select_related("application__job__company", "application__candidate").get(
        pk=offer.pk
    )
    _check_open_for_candidate(offer)
    cand = offer.application.candidate
    verify_otp(
        company_slug=offer.application.job.company.slug,
        email=cand.email,
        user_type="candidate",
        code=code,
        purpose=OtpPurpose.OFFER_ACCEPT,
        request=request,
    )  # attempts are kept even when the code is wrong
    with transaction.atomic():
        offer = _lock(offer)
        if offer.status != OS.SENT:
            raise HiringError("not_open", "This offer cannot be answered.", 409)
        offer.status = OS.ACCEPTED
        offer.accepted_at = timezone.now()
        offer.accepted_ip = client_ip(request)
        offer.save()
        app = offer.application
        change_status(app, CandidateStatus.OFFER_ACCEPTED)
        OnboardingDocument.objects.bulk_create(
            [
                OnboardingDocument(company_id=offer.company_id, application=app, kind=k)
                for k in DocumentKind.values
            ],
            ignore_conflicts=True,
        )
        Joining.objects.update_or_create(
            application=app,
            defaults={
                "company_id": offer.company_id,
                "joining_date": offer.joining_date,
                "status": Joining.Status.PENDING,
            },
        )
        log_event(
            company=offer.company_id,
            actor=getattr(request, "user", None),
            action="offer.accepted",
            obj=offer,
            changes={"accepted_at": offer.accepted_at.isoformat(), "ip": offer.accepted_ip},
        )
        _event(offer, "offer_accepted", "Offer accepted with email OTP", {"ip": offer.accepted_ip})
        if app.owner_id:
            notify(
                app.owner,
                kind="offer_accepted",
                title=f"Offer accepted: {app.candidate.full_name}",
                link=f"/onboarding/{app.pk}",
            )
    return offer


def decline(offer, *, reason: str, request=None) -> tuple[Offer, list[dict]]:
    reason = (reason or "").strip()
    if not reason:
        raise HiringError("reason_required", "Please tell us why you decline.")
    _check_open_for_candidate(offer)  # outside the transaction: an expiry is kept
    with transaction.atomic():
        offer = _lock(offer)
        if offer.status != OS.SENT:
            raise HiringError("not_open", "This offer cannot be answered.", 409)
        offer.status, offer.declined_at, offer.decline_reason = OS.DECLINED, timezone.now(), reason
        offer.save()
        log_event(
            company=offer.company_id,
            actor=getattr(request, "user", None),
            action="offer.declined",
            obj=offer,
            reason=reason,
        )
        change_status(offer.application, CandidateStatus.OFFER_DECLINED, reason=reason)
        suggestions = _suggest_next(offer, f"Offer declined: {reason}")
    return offer, suggestions


def _suggest_next(offer, why: str) -> list[dict]:
    app = offer.application
    suggestions = next_best(app)
    _event(
        offer,
        "next_best_suggested",
        "Next-best candidates suggested",
        {"why": why, "suggestions": suggestions},
    )
    if app.owner_id:
        names = ", ".join(f"{s['candidate_name']} ({s['score']})" for s in suggestions[:3])
        notify(
            app.owner,
            kind="next_best",
            title=f"{why[:120]} – next best: {names or 'none'}",
            link=f"/jobs/{app.job_id}",
        )
    return suggestions


# ------------------------------------------------------------------ beat: reminder, expiry


def expire(offer) -> Offer:
    with transaction.atomic():
        offer = _lock(offer)
        if offer.status != OS.SENT or timezone.now() <= offer.valid_until:
            return offer
        offer.status = OS.EXPIRED
        offer.save()
        log_event(company=offer.company_id, action="offer.expired", obj=offer)
        change_status(
            offer.application, CandidateStatus.ON_HOLD, reason="Offer expired without a reply"
        )
        _suggest_next(offer, "Offer expired")
    return offer


def run_offer_clock() -> dict:
    now = timezone.now()
    done = {"reminded": 0, "expired": 0}
    for offer in Offer.objects.filter(status=OS.SENT).select_related("application__job__company"):
        if offer.valid_until and now > offer.valid_until:
            expire(offer)
            done["expired"] += 1
            continue
        day = int(get_setting(offer.application.job.company, "offer.reminder_day"))
        if offer.reminder_sent_at is None and now >= offer.sent_at + timedelta(days=day - 1):
            _message(offer, "offer_reminder")
            Offer.objects.filter(pk=offer.pk).update(reminder_sent_at=now)
            done["reminded"] += 1
    return done


# ------------------------------------------------------------------ onboarding + joining


def confirm_upload(doc: OnboardingDocument, *, path: str, original_name: str) -> OnboardingDocument:
    if doc.status == DocumentStatus.VERIFIED:
        raise HiringError("already_verified", "This document is already verified.", 409)
    prefix = f"companies/{doc.company_id}/onboarding/{doc.application_id}/{doc.kind}-"
    if not path.startswith(prefix):
        raise HiringError("invalid_path", "Upload the file with the upload URL first.")
    doc.path, doc.original_name = path, original_name[:255]
    doc.status, doc.uploaded_at = DocumentStatus.UPLOADED, timezone.now()
    doc.save()
    return doc


@transaction.atomic
def verify(
    doc: OnboardingDocument, *, approve: bool, reason: str, actor, request=None
) -> OnboardingDocument:
    doc = (
        OnboardingDocument.objects.select_for_update()
        .select_related("application__candidate", "application__job__company")
        .get(pk=doc.pk)
    )
    if doc.status != DocumentStatus.UPLOADED:
        raise HiringError("not_uploaded", "Only uploaded documents can be checked.", 409)
    reason = (reason or "").strip()
    if not approve and not reason:
        raise HiringError("reason_required", "Write why the document is rejected.")
    doc.status = DocumentStatus.VERIFIED if approve else DocumentStatus.REJECTED
    doc.reject_reason = "" if approve else reason
    doc.verified_by, doc.verified_at = actor, timezone.now()
    doc.save()
    log_event(
        company=doc.company_id,
        actor=actor,
        action=f"document.{doc.status}",
        obj=doc,
        reason=reason,
        request=request,
    )
    if not approve:
        cand = doc.application.candidate
        try:
            send_message(
                doc.application.job.company,
                channel="email",
                to=cand.email,
                template_code="document_rejected",
                context={
                    "name": cand.full_name,
                    "document": doc.get_kind_display(),
                    "reason": reason,
                    "portal_url": f"{settings.CAREER_SITE_URL}/portal/onboarding",
                },
                related=doc,
            )
        except TemplateNotFound:
            pass
    return doc


@transaction.atomic
def update_joining(
    joining: Joining,
    *,
    status: str,
    actor,
    joined_on=None,
    joining_date=None,
    reason: str = "",
    request=None,
) -> Joining:
    joining = (
        Joining.objects.select_for_update()
        .select_related("application__candidate", "application__job")
        .get(pk=joining.pk)
    )
    reason = (reason or "").strip()
    app = joining.application
    if status not in Joining.Status.values:
        raise HiringError("invalid_status", "Unknown joining status.")
    if status == Joining.Status.JOINED:
        open_docs = app.onboarding_documents.exclude(status=DocumentStatus.VERIFIED).count()
        if open_docs:
            raise HiringError(
                "documents_pending",
                f"{open_docs} onboarding document(s) are not verified yet.",
                409,
            )
    if status == Joining.Status.NOT_JOINED and not reason:
        raise HiringError("reason_required", "Write why the candidate did not join.")
    joining.status, joining.reason = status, reason
    if joining_date:
        joining.joining_date = joining_date
    if status == Joining.Status.JOINED:
        joining.joined_on = joined_on or timezone.localdate()
    joining.save()
    log_event(
        company=joining.company_id,
        actor=actor,
        action=f"joining.{status}",
        obj=joining,
        reason=reason,
        request=request,
    )
    if status == Joining.Status.JOINED:
        change_status(app, CandidateStatus.JOINED, actor=actor)
    elif status == Joining.Status.NOT_JOINED:
        change_status(app, CandidateStatus.WITHDRAWN, actor=actor, reason=f"Did not join: {reason}")
        offer = app.offers.filter(status=OS.ACCEPTED).first()
        if offer:
            _suggest_next(offer, f"Did not join: {reason}")
    return joining


def joining_reminders() -> int:
    """Beat: remind candidates 3 days and 1 day before the joining date."""
    today = timezone.localdate()
    sent = 0
    for j in Joining.objects.filter(
        status__in=[Joining.Status.PENDING, Joining.Status.CONFIRMED],
        joining_date__in=[today + timedelta(days=3), today + timedelta(days=1)],
    ).select_related("application__candidate", "application__job__company"):
        cand = j.application.candidate
        try:
            send_message(
                j.application.job.company,
                channel="email",
                to=cand.email,
                template_code="joining_reminder",
                context={
                    "name": cand.full_name,
                    "job_title": j.application.job.title,
                    "joining_date": j.joining_date.strftime("%d %b %Y"),
                },
                related=j,
            )
            sent += 1
        except TemplateNotFound:
            pass
    return sent
