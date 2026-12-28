from django.conf import settings
from django.contrib.auth import get_user_model
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from core.throttles import LoginThrottle
from core.token_utils import issue_auth_token


class LoginView(ObtainAuthToken):
    """Kuingia kwa token yenye muda wa siku 30."""
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        token = issue_auth_token(serializer.validated_data["user"])
        return Response({"token": token.key})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def google_login(request):
    """
    Inapokea Google ID token kutoka frontend, inaithibitisha na Google,
    kisha inarudisha token ya DRF ya kawaida (sawa na /api/auth/token/).
    Haitengenezi akaunti mpya: email lazima iwe tayari kwenye mfumo.
    """
    raw = request.data.get("id_token", "")
    if not raw:
        return Response({"detail": "id_token inahitajika."}, status=status.HTTP_400_BAD_REQUEST)

    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        return Response(
            {"detail": "Google login haijawekwa kwenye seva."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    try:
        info = google_id_token.verify_oauth2_token(
            raw, google_requests.Request(), client_id
        )
    except ValueError:
        return Response({"detail": "Token ya Google si sahihi."}, status=status.HTTP_401_UNAUTHORIZED)

    if not info.get("email_verified"):
        return Response(
            {"detail": "Email ya Google haijathibitishwa."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    email = (info.get("email") or "").strip()
    User = get_user_model()
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return Response(
            {"detail": "Akaunti ya email hii haipo. Wasiliana na owner wako."},
            status=status.HTTP_403_FORBIDDEN,
        )

    token = issue_auth_token(user)
    return Response({"token": token.key})
