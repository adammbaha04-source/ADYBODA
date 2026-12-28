from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from fleet.models import MaintenanceNotification, PushSubscription


class MaintenanceNotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = MaintenanceNotification.objects.filter(user=request.user).select_related("maintenance__vehicle")[:100]
        return Response([{
            "id": row.id, "kind": row.kind, "title": row.title, "body": row.body,
            "created_at": row.created_at, "read_at": row.read_at,
            "maintenance_id": row.maintenance_id,
            "vehicle_name": row.maintenance.vehicle.name,
            "scheduled_date": row.maintenance.scheduled_date,
        } for row in rows])


class MaintenanceNotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        row = get_object_or_404(MaintenanceNotification, pk=pk, user=request.user)
        if row.read_at is None:
            row.read_at = timezone.now()
            row.save(update_fields=["read_at"])
        return Response({"id": row.id, "read_at": row.read_at})


class PushConfigView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        key = getattr(settings, "VAPID_PUBLIC_KEY", "")
        return Response({"enabled": bool(key), "public_key": key})


class PushSubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        payload = request.data
        endpoint = str(payload.get("endpoint") or "").strip()
        keys = payload.get("keys") or {}
        p256dh = str(keys.get("p256dh") or "").strip()
        auth = str(keys.get("auth") or "").strip()
        if not endpoint.startswith("https://") or not p256dh or not auth:
            return Response({"detail": "Push subscription is incomplete."}, status=400)
        row, _ = PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={"user": request.user, "p256dh": p256dh, "auth": auth},
        )
        return Response({"id": row.id}, status=201)

    def delete(self, request):
        endpoint = str(request.data.get("endpoint") or "").strip()
        if not endpoint:
            return Response({"detail": "Endpoint is required."}, status=400)
        PushSubscription.objects.filter(user=request.user, endpoint=endpoint).delete()
        return Response(status=204)
