from datetime import timedelta

from django.utils import timezone
from rest_framework.authtoken.models import Token

from fleet.models import AuthTokenExpiry


TOKEN_LIFETIME = timedelta(days=30)


def issue_auth_token(user):
    """Create or refresh the user's shared DRF token for 30 days."""
    token, _ = Token.objects.get_or_create(user=user)
    AuthTokenExpiry.objects.update_or_create(
        token=token,
        defaults={"expires_at": timezone.now() + TOKEN_LIFETIME},
    )
    return token
