from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from rest_framework import status
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.throttles import AccountLoginThrottle, LoginThrottle
from core.token_utils import issue_device_session, refresh_device_session
from fleet.models import DeviceSession


class LoginView(ObtainAuthToken):
    """Kuingia kwa session ya kifaa yenye access token ya siku 30."""
    throttle_classes = [LoginThrottle, AccountLoginThrottle]

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        credentials = issue_device_session(serializer.validated_data["user"], request)
        return Response(credentials)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def refresh_login(request):
    raw = str(request.data.get("refresh_token") or "").strip()
    if not raw:
        return Response({"detail": "refresh_token inahitajika."}, status=400)
    credentials = refresh_device_session(raw)
    if credentials is None:
        return Response({"detail": "Session imeisha au imefungwa. Ingia tena."}, status=401)
    return Response(credentials)


class DeviceSessionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = DeviceSession.objects.filter(
            user=request.user, revoked_at__isnull=True, expires_at__gt=timezone.now()
        ).order_by("-last_seen_at")
        return Response([{
            "id": str(s.session_id),
            "device_name": s.device_name,
            "created_at": s.created_at.isoformat(),
            "last_seen_at": s.last_seen_at.isoformat(),
            "current": getattr(request.auth, "session_id", None) == s.session_id,
        } for s in sessions])

    def delete(self, request):
        session_id = str(request.data.get("session_id") or "")
        session = DeviceSession.objects.filter(
            user=request.user, session_id=session_id, revoked_at__isnull=True
        ).first()
        if session is None:
            return Response({"detail": "Kifaa hakijapatikana."}, status=404)
        session.revoked_at = timezone.now()
        session.save(update_fields=["revoked_at"])
        return Response(status=204)



class UpgradeLegacySessionView(APIView):
    """Move an existing legacy shared token to a device session without signing out."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if isinstance(request.auth, DeviceSession):
            return Response({"detail": "Kifaa hiki tayari kina session mpya."}, status=409)
        return Response(issue_device_session(request.user, request))

class LogoutAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        now = timezone.now()
        DeviceSession.objects.filter(user=request.user, revoked_at__isnull=True).update(revoked_at=now)
        # Revoke grandfathered shared tokens too.
        from rest_framework.authtoken.models import Token
        Token.objects.filter(user=request.user).delete()
        return Response(status=204)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def google_login(request):
    raw = request.data.get("id_token", "")
    if not raw:
        return Response({"detail": "id_token inahitajika."}, status=status.HTTP_400_BAD_REQUEST)
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        return Response({"detail": "Google login haijawekwa kwenye seva."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    try:
        info = google_id_token.verify_oauth2_token(raw, google_requests.Request(), client_id)
    except ValueError:
        return Response({"detail": "Token ya Google si sahihi."}, status=status.HTTP_401_UNAUTHORIZED)
    if not info.get("email_verified"):
        return Response({"detail": "Email ya Google haijathibitishwa."}, status=status.HTTP_401_UNAUTHORIZED)
    email = (info.get("email") or "").strip()
    User = get_user_model()
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return Response({"detail": "Akaunti ya email hii haipo. Wasiliana na owner wako."}, status=status.HTTP_403_FORBIDDEN)
    return Response(issue_device_session(user, request))
