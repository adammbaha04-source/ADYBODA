import re
from datetime import date

from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from fleet.access import ScopedPermission, role_of, vehicles_for
from fleet.engine import months_between
from fleet.enterprise_kpis import build_enterprise_kpis


_MONTH = re.compile(r"^\\d{4}-\\d{2}$")


class EnterpriseKPIView(APIView):
    """GET /api/kpis/summary/?from=YYYY-MM&to=YYYY-MM[&vehicle=<id>]"""
    permission_classes = [ScopedPermission]

    def get(self, request):
        if role_of(request.user) != "owner":
            return Response({"detail": "KPI za biashara zinapatikana kwa Owner pekee."}, status=403)
        start = request.query_params.get("from", "")
        end = request.query_params.get("to", "")
        if not _MONTH.match(start) or not _MONTH.match(end) or start > end:
            return Response({"detail": "Tumia from=YYYY-MM na to=YYYY-MM kwa mpangilio sahihi."}, status=400)
        try:
            date.fromisoformat(start + "-01")
            date.fromisoformat(end + "-01")
            if len(months_between(start, end)) > 36:
                return Response({"detail": "Chagua kipindi kisichozidi miezi 36."}, status=400)
        except (ValueError, TypeError):
            return Response({"detail": "Mwezi si sahihi."}, status=400)
        raw_vehicle = request.query_params.get("vehicle")
        vehicle_id = None
        if raw_vehicle:
            if not raw_vehicle.isdigit():
                return Response({"detail": "Vehicle si sahihi."}, status=400)
            vehicle_id = get_object_or_404(vehicles_for(request.user), pk=int(raw_vehicle)).id
        return Response(build_enterprise_kpis(request.user, start, end, vehicle_id))
