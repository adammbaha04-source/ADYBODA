"""GitHub Actions OIDC-protected endpoint for production incident analysis."""
import jwt
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from fleet.incident_ai import analyze_incident, verify_github_oidc, _safe_incident


class GitHubMonitorPermission(BasePermission):
    def has_permission(self, request, view):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        try:
            request.github_monitor_claims = verify_github_oidc(header[7:].strip())
            return True
        except Exception:
            return False


class IncidentAnalysisView(APIView):
    authentication_classes = []
    permission_classes = [GitHubMonitorPermission]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "incident_ai"

    def post(self, request):
        try:
            incident = _safe_incident(request.data)
        except ValueError as exc:
            return Response({"status": "rejected", "detail": str(exc)}, status=400)
        result = analyze_incident(incident)
        status_code = 200 if result["status"] in ("analyzed", "duplicate_suppressed", "daily_limit") else 503
        return Response(result, status=status_code)
