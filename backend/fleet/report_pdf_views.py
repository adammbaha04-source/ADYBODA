import logging

from django.http import HttpResponse
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from fleet.access import role_of
from fleet.engine import months_between
from fleet.pdf_report import build_pdf
from fleet.reports import build_report
from fleet.enterprise_kpis import build_enterprise_kpis

log = logging.getLogger(__name__)


class ReportPdfView(APIView):
    """GET /api/reports/pdf/?from=YYYY-MM&to=YYYY-MM[&vehicle=<id>] -> downloadable PDF. Owner only."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if role_of(request.user) != "owner":
            raise PermissionDenied("Owner only.")
        start = request.query_params.get("from", "")
        end = request.query_params.get("to", "")
        if len(start) != 7 or len(end) != 7 or start > end:
            return Response({"detail": "Use from=YYYY-MM and to=YYYY-MM, with from before to."}, status=400)
        if len(months_between(start, end)) > 36:
            return Response({"detail": "Choose 36 months or fewer."}, status=400)
        vid = request.query_params.get("vehicle")
        if vid is not None:
            if not vid.isdigit() or int(vid) <= 0:
                return Response({"detail": "Invalid vehicle ID."}, status=400)
            vehicle_id = int(vid)
        else:
            vehicle_id = None
        try:
            data = build_report(request.user, start, end, vehicle_id)
            data["enterprise_kpis"] = build_enterprise_kpis(request.user, start, end, vehicle_id)
            pdf = build_pdf(data)
        except Exception:
            # Keep internal exception details in server logs; never expose them to clients.
            log.exception("PDF report generation failed for owner_id=%s, period=%s..%s, vehicle_id=%s",
                          request.user.pk, start, end, vehicle_id)
            return Response({"detail": "Imeshindikana kutengeneza PDF ya ripoti. Jaribu tena baadaye."}, status=500)
        name = f"ripoti_{start}_{end}.pdf"
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{name}"'
        return resp
