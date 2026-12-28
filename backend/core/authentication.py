import hashlib

from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from fleet.models import AuthTokenExpiry, DeviceSession


class ExpiringTokenAuthentication(TokenAuthentication):
    """Authenticate device sessions and continue accepting grandfathered DRF tokens."""

    def authenticate_credentials(self, key):
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        session = DeviceSession.objects.select_related("user").filter(
            access_token_hash=digest, revoked_at__isnull=True
        ).first()
        if session is not None:
            now = timezone.now()
            if not session.user.is_active:
                session.revoked_at = now
                session.save(update_fields=["revoked_at"])
                raise AuthenticationFailed("Akaunti haijaruhusiwa kuingia.")
            if session.expires_at <= now:
                if session.refresh_expires_at <= now:
                    session.revoked_at = now
                    session.save(update_fields=["revoked_at"])
                raise AuthenticationFailed("Token imeisha muda. Jaribu kuhuisha session.")
            return session.user, session

        user, token = super().authenticate_credentials(key)
        expiry = AuthTokenExpiry.objects.filter(token=token).only("expires_at").first()
        if expiry is not None and expiry.expires_at <= timezone.now():
            token.delete()
            raise AuthenticationFailed("Token imeisha muda. Ingia tena.")
        return user, token
