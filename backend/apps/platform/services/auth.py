"""Login services: staff password login, portal email OTP, JWT issuing."""

from __future__ import annotations

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from apps.platform.models import Company, OtpCode, OtpPurpose, User, UserType
from apps.platform.services.audit import client_ip, log_event
from common.exceptions import APIError
from common.hashing import email_hash, hmac_hash

INVALID_LOGIN = APIError(
    "invalid_credentials", "Email or password is incorrect.", status.HTTP_401_UNAUTHORIZED
)


def issue_tokens(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    refresh["company_id"] = user.company_id
    refresh["user_type"] = user.user_type
    access = refresh.access_token  # copies the custom claims
    return {"access": str(access), "refresh": str(refresh)}


def _active_company(slug: str | None) -> Company | None:
    if not slug:
        return None
    company = Company.objects.filter(slug=slug, is_active=True).first()
    if company is None:
        raise APIError("company_not_found", "Company not found.", status.HTTP_404_NOT_FOUND)
    return company


def _fail_key(email: str, company_slug: str | None) -> str:
    return f"login-fail:{company_slug or '-'}:{email_hash(email)}"


def staff_login(*, email: str, password: str, company_slug: str | None, request=None) -> User:
    """Password login. After LOGIN_MAX_FAILURES wrong passwords for the same email the account
    is locked for LOGIN_LOCK_MINUTES (brute-force protection on top of the IP throttle)."""
    from django.core.cache import cache

    key = _fail_key(email, company_slug)
    if cache.get(key, 0) >= settings.LOGIN_MAX_FAILURES:
        raise APIError(
            "login_locked",
            f"Too many wrong passwords. Try again in {settings.LOGIN_LOCK_MINUTES} minutes.",
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
    try:
        user = _staff_login(email=email, password=password, company_slug=company_slug)
    except APIError as exc:
        if exc.error_code == "invalid_credentials":
            cache.add(key, 0, settings.LOGIN_LOCK_MINUTES * 60)
            failures = cache.incr(key)
            if failures >= settings.LOGIN_MAX_FAILURES:
                log_event(
                    company=_active_company(company_slug),
                    action="auth.login_locked",
                    object_type="login",
                    object_id=email_hash(email)[:16],
                    request=request,
                )
        raise
    cache.delete(key)
    log_event(company=user.company, actor=user, action="auth.login", obj=user, request=request)
    return user


def _staff_login(*, email: str, password: str, company_slug: str | None) -> User:
    users = User.objects.select_related("company").filter(
        email_hash=email_hash(email), user_type=UserType.STAFF, company__is_active=True
    )
    company = _active_company(company_slug)
    if company:
        users = users.filter(company=company)
    candidates = list(users[:2])
    if len(candidates) > 1:
        raise APIError(
            "company_required", "This email is used in more than one company; choose one."
        )
    user = candidates[0] if candidates else None
    # Always run a hash check so response time does not reveal whether the email exists.
    if user is None:
        User().set_password(password)
        raise INVALID_LOGIN
    if not user.is_active or not user.check_password(password):
        raise INVALID_LOGIN
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return user


def _hash_code(otp_user_id: int, code: str) -> str:
    return hmac_hash(f"{otp_user_id}:{code}", purpose="otp")


def _portal_user(company: Company, email: str, user_type: str) -> User | None:
    return User.objects.filter(
        company=company, user_type=user_type, email_hash=email_hash(email), is_active=True
    ).first()


@transaction.atomic
def request_otp(
    *, company_slug: str, email: str, user_type: str, purpose: str = OtpPurpose.LOGIN, request=None
) -> None:
    """Always returns normally (the API answers 202) so the caller cannot learn whether the
    email exists. Old unused codes are invalidated; at most OTP_MAX_REQUESTS_PER_HOUR codes."""
    from apps.platform.messaging import send_email

    if user_type not in (UserType.CLIENT, UserType.CANDIDATE):
        raise APIError("invalid_user_type", "OTP login is for client and candidate portals.")
    company = _active_company(company_slug)
    user = _portal_user(company, email, user_type)
    if user is None:
        return

    now = timezone.now()
    recent = OtpCode.objects.filter(
        user=user, purpose=purpose, created_at__gte=now - timedelta(hours=1)
    ).count()
    if recent >= settings.OTP_MAX_REQUESTS_PER_HOUR:
        raise APIError(
            "otp_rate_limited",
            "Too many codes requested. Try again later.",
            status.HTTP_429_TOO_MANY_REQUESTS,
        )

    OtpCode.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(used_at=now)
    code = f"{secrets.randbelow(10**6):06d}"
    OtpCode.objects.create(
        company=company,
        user=user,
        purpose=purpose,
        code_hash=_hash_code(user.pk, code),
        expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES),
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        ip=client_ip(request),
    )
    send_email(
        company,
        to=user.email,
        template_code=f"otp_{purpose}",
        context={"name": user.full_name, "code": code, "minutes": settings.OTP_TTL_MINUTES},
        related=user,
    )


def verify_otp(
    *,
    company_slug: str,
    email: str,
    user_type: str,
    code: str,
    purpose: str = OtpPurpose.LOGIN,
    request=None,
) -> User:
    """Single use, expires after OTP_TTL_MINUTES, locked after max_attempts wrong codes.
    The failed-attempt counter is committed before the error is raised (never rolled back)."""
    company = _active_company(company_slug)
    user = _portal_user(company, email, user_type)
    outcome = "invalid"
    with transaction.atomic():
        otp = (
            OtpCode.objects.select_for_update()
            .filter(user=user, purpose=purpose, used_at__isnull=True)
            .order_by("-created_at")
            .first()
            if user
            else None
        )
        if otp is None or otp.expires_at <= timezone.now():
            outcome = "invalid"
        elif otp.attempts >= otp.max_attempts:
            outcome = "locked"
        elif not secrets.compare_digest(otp.code_hash, _hash_code(user.pk, code.strip())):
            otp.attempts += 1
            otp.save(update_fields=["attempts", "updated_at"])
            outcome = "locked" if otp.attempts >= otp.max_attempts else "invalid"
        else:
            otp.used_at = timezone.now()
            otp.save(update_fields=["used_at", "updated_at"])
            user.last_login = otp.used_at
            user.save(update_fields=["last_login"])
            outcome = "ok"

    if outcome == "locked":
        raise APIError("otp_locked", "Too many wrong attempts. Request a new code.")
    if outcome != "ok":
        raise APIError("otp_invalid", "The code is wrong or has expired.")
    log_event(company=company, actor=user, action=f"auth.otp_{purpose}", obj=user, request=request)
    return user
