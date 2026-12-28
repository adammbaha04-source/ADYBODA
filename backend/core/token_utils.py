import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework.authtoken.models import Token

from fleet.models import AuthTokenExpiry, DeviceSession


TOKEN_LIFETIME = timedelta(days=30)
REFRESH_LIFETIME = timedelta(days=90)


def issue_auth_token(user):
    """Legacy shared-token issuer retained only for compatibility paths."""
    token, _ = Token.objects.get_or_create(user=user)
    AuthTokenExpiry.objects.update_or_create(
        token=token,
        defaults={"expires_at": timezone.now() + TOKEN_LIFETIME},
    )
    return token


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def issue_device_session(user, request):
    """Issue independent access/refresh credentials for one browser or device."""
    access_token = secrets.token_urlsafe(32)
    refresh_token = secrets.token_urlsafe(48)
    device_id = (request.headers.get("X-Device-ID") or "").strip()[:100]
    if not device_id:
        device_id = secrets.token_urlsafe(18)
    device_name = (request.headers.get("X-Device-Name") or "Kifaa hiki").strip()[:120]
    now = timezone.now()
    # A fresh login from the same browser replaces its previous active session.
    DeviceSession.objects.filter(
        user=user, device_id=device_id, revoked_at__isnull=True
    ).update(revoked_at=now)
    session = DeviceSession.objects.create(
        user=user,
        device_id=device_id,
        device_name=device_name,
        access_token_hash=_digest(access_token),
        refresh_token_hash=_digest(refresh_token),
        expires_at=now + TOKEN_LIFETIME,
        refresh_expires_at=now + REFRESH_LIFETIME,
    )
    return {
        "token": access_token,
        "refresh_token": refresh_token,
        "session_id": str(session.session_id),
        "expires_at": session.expires_at.isoformat(),
    }


def refresh_device_session(raw_refresh_token):
    """Rotate both credentials atomically; a refresh token can be used only once."""
    from django.db import transaction
    from django.utils.crypto import constant_time_compare

    digest = _digest(raw_refresh_token)
    with transaction.atomic():
        session = DeviceSession.objects.select_for_update().select_related("user").filter(
            refresh_token_hash=digest, revoked_at__isnull=True
        ).first()
        if session is None or not session.user.is_active:
            return None
        now = timezone.now()
        if session.refresh_expires_at <= now:
            session.revoked_at = now
            session.save(update_fields=["revoked_at"])
            return None
        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(48)
        session.access_token_hash = _digest(access_token)
        session.refresh_token_hash = _digest(refresh_token)
        session.expires_at = now + TOKEN_LIFETIME
        session.refresh_expires_at = now + REFRESH_LIFETIME
        session.save(update_fields=[
            "access_token_hash", "refresh_token_hash", "expires_at",
            "refresh_expires_at", "last_seen_at",
        ])
        return {
            "token": access_token,
            "refresh_token": refresh_token,
            "session_id": str(session.session_id),
            "expires_at": session.expires_at.isoformat(),
        }
