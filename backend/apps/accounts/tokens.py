"""
Single-use hashed token generation, verification, session revocation,
and transactional auth emails (email verification, password reset, security alerts).
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.mail import send_mail
from django.utils import timezone

from .models import AuthToken, UserSessionRecord

logger = logging.getLogger(__name__)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_auth_token(user, purpose: str, ttl_minutes: int) -> str:
    """Invalidate any prior unused tokens for this user+purpose, then issue a new single-use token."""
    AuthToken.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    raw = secrets.token_urlsafe(32)
    AuthToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=_hash_token(raw),
        expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
    )
    return raw


def consume_auth_token(raw_token: str, purpose: str):
    """
    Validate and atomically consume a single-use token.
    Returns User if valid, else None.
    """
    if not raw_token or len(raw_token) < 16:
        return None
    token_hash = _hash_token(raw_token.strip())
    now = timezone.now()
    tok = (
        AuthToken.objects.select_related("user")
        .filter(
            token_hash=token_hash,
            purpose=purpose,
            used_at__isnull=True,
            expires_at__gt=now,
        )
        .first()
    )
    if not tok:
        return None
    # Atomically mark used
    updated = AuthToken.objects.filter(id=tok.id, used_at__isnull=True).update(used_at=now)
    if updated != 1:
        return None
    # Invalidate any other outstanding tokens for this user+purpose
    AuthToken.objects.filter(user=tok.user, purpose=purpose, used_at__isnull=True).update(used_at=now)
    return tok.user


def _frontend_base_url() -> str:
    return getattr(settings, "FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")


def send_verification_email(user, raw_token: str) -> None:
    verify_url = f"{_frontend_base_url()}/verify-email?token={raw_token}"
    subject = "Verify your JobPilot email address"
    body = (
        f"Hello {user.full_name or user.email},\n\n"
        f"Please verify your JobPilot account by opening the link below (expires in 24 hours):\n"
        f"{verify_url}\n\n"
        f"If you did not create this account, you can safely ignore this email."
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception as exc:
        logger.warning("Could not send verification email to %s: %s", user.email, exc)


def send_password_reset_email(user, raw_token: str) -> None:
    reset_url = f"{_frontend_base_url()}/reset-password?token={raw_token}"
    subject = "Reset your JobPilot password"
    body = (
        f"Hello {user.full_name or user.email},\n\n"
        f"Use the single-use link below to reset your password (expires in 30 minutes):\n"
        f"{reset_url}\n\n"
        f"If you did not request a password reset, please ignore this email."
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception as exc:
        logger.warning("Could not send password reset email to %s: %s", user.email, exc)


def send_password_changed_email(user) -> None:
    subject = "Your JobPilot password was changed"
    body = (
        f"Hello {user.full_name or user.email},\n\n"
        f"This is a confirmation that your JobPilot password was just changed. "
        f"All other active sessions have been signed out.\n\n"
        f"If this was not you, reset your password immediately."
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception as exc:
        logger.warning("Could not send password changed email: %s", exc)


def get_client_ip(request):
    if not request:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record_user_session(user, request, remember_me: bool = False) -> UserSessionRecord | None:
    sk = request.session.session_key
    if not sk:
        request.session.save()
        sk = request.session.session_key
    if not sk:
        return None
    expiry = request.session.get_expiry_date()
    ua = (request.META.get("HTTP_USER_AGENT") or "")[:300]
    ip = get_client_ip(request)
    rec, _ = UserSessionRecord.objects.update_or_create(
        session_key=sk,
        defaults={
            "user": user,
            "ip_address": ip,
            "user_agent": ua,
            "remember_me": remember_me,
            "expires_at": expiry,
            "revoked_at": None,
        },
    )
    return rec


def revoke_other_sessions(user, keep_session_key: str | None = None) -> int:
    qs = UserSessionRecord.objects.filter(user=user, revoked_at__isnull=True)
    if keep_session_key:
        qs = qs.exclude(session_key=keep_session_key)
    keys = list(qs.values_list("session_key", flat=True))
    count = qs.update(revoked_at=timezone.now())
    if keys:
        Session.objects.filter(session_key__in=keys).delete()
    return count


def revoke_session_by_key(user, session_key: str) -> bool:
    rec = UserSessionRecord.objects.filter(user=user, session_key=session_key, revoked_at__isnull=True).first()
    if not rec:
        return False
    rec.revoked_at = timezone.now()
    rec.save(update_fields=["revoked_at"])
    Session.objects.filter(session_key=session_key).delete()
    return True
