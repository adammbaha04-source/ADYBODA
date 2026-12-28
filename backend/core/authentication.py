from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from fleet.models import AuthTokenExpiry


class ExpiringTokenAuthentication(TokenAuthentication):
    """Enforce expiry for tokens issued after rollout; grandfather legacy tokens."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        expiry = AuthTokenExpiry.objects.filter(token=token).only("expires_at").first()
        if expiry is not None and expiry.expires_at <= timezone.now():
            token.delete()
            raise AuthenticationFailed("Token imeisha muda. Ingia tena.")
        return user, token
