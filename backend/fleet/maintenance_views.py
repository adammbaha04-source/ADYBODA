import calendar
from datetime import date, timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from fleet.access import ScopedPermission, vehicles_for
from fleet.models import MaintenanceSchedule, ServiceRecord
from fleet.serializers_maintenance import MaintenanceScheduleSerializer


class MaintenanceScheduleViewSet(viewsets.ModelViewSet):
    serializer_class = MaintenanceScheduleSerializer
    permission_classes = [ScopedPermission]
    manager_can_write = True

    def get_queryset(self):
        qs = MaintenanceSchedule.objects.filter(
            vehicle__in=vehicles_for(self.request.user)
        ).select_related("vehicle")
        vehicle_id = self.request.query_params.get("vehicle")
        status = self.request.query_params.get("status")
        month = self.request.query_params.get("month")
        if vehicle_id:
            if not vehicle_id.isdigit() or int(vehicle_id) <= 0:
                raise ValidationError({"vehicle": "Vehicle ID lazima iwe namba halali."})
            qs = qs.filter(vehicle_id=int(vehicle_id))
        if status:
            qs = qs.filter(status=status)
        if month:
            try:
                year, month_number = [int(part) for part in month.split("-")]
                if not 1 <= month_number <= 12:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValidationError({"month": "Use YYYY-MM."})
            qs = qs.filter(scheduled_date__year=year, scheduled_date__month=month_number)
        return qs

    def perform_create(self, serializer):
        vehicle_id = self.request.data.get("vehicle")
        vehicle = get_object_or_404(vehicles_for(self.request.user), pk=vehicle_id)
        serializer.save(vehicle=vehicle, created_by=self.request.user)

    def _locked_item(self, pk):
        # Lock the schedule row while applying a state transition. This prevents
        # two simultaneous completion requests from creating duplicate expenses
        # or duplicate recurring schedules.
        item = self.get_queryset().select_for_update().get(pk=pk)
        self.check_object_permissions(self.request, item)
        return item

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def start(self, request, pk=None):
        item = self._locked_item(pk)
        if item.status in ("completed", "cancelled"):
            raise ValidationError({"status": "This maintenance item cannot be started."})
        if item.status != "in_progress":
            item.status = "in_progress"
            item.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def complete(self, request, pk=None):
        item = self._locked_item(pk)
        if item.status == "completed":
            raise ValidationError({"status": "This maintenance item has already been completed."})
        if item.status == "cancelled":
            raise ValidationError({"status": "Cancelled maintenance cannot be completed."})

        try:
            actual_cost = int(request.data.get("actual_cost"))
        except (TypeError, ValueError):
            raise ValidationError({"actual_cost": "Enter the actual amount paid."})
        if actual_cost < 0:
            raise ValidationError({"actual_cost": "Amount cannot be negative."})

        completed_date_value = request.data.get("completed_date") or timezone.localdate().isoformat()
        try:
            completed_date = date.fromisoformat(str(completed_date_value))
        except (TypeError, ValueError):
            raise ValidationError({"completed_date": "Use YYYY-MM-DD."})

        item.actual_cost = actual_cost
        item.completed_date = completed_date
        item.status = "completed"
        item.save(update_fields=["actual_cost", "completed_date", "status", "updated_at"])

        # Only create a business expense when the user explicitly opts in.
        if request.data.get("create_service_record") is True:
            record = ServiceRecord.objects.create(
                vehicle=item.vehicle,
                day=completed_date,
                tool=item.title[:80],
                count=1,
                unit_price=actual_cost,
                seller=item.mechanic[:80],
                note=item.notes[:200],
            )
            item.service_record = record
            item.save(update_fields=["service_record", "updated_at"])

        # Keep the completed occurrence as history and create one next occurrence.
        if item.repeat_type != "none":
            if item.repeat_type == "weekly":
                next_date = completed_date + timedelta(days=7)
            elif item.repeat_type == "monthly":
                month_index = completed_date.month
                year = completed_date.year + month_index // 12
                month_number = month_index % 12 + 1
                next_date = date(
                    year,
                    month_number,
                    min(completed_date.day, calendar.monthrange(year, month_number)[1]),
                )
            else:
                next_date = completed_date + timedelta(days=7 * max(1, item.repeat_interval))

            MaintenanceSchedule.objects.create(
                vehicle=item.vehicle,
                title=item.title,
                category=item.category,
                scheduled_date=next_date,
                repeat_type=item.repeat_type,
                repeat_interval=item.repeat_interval,
                estimated_cost=item.estimated_cost,
                mechanic=item.mechanic,
                notes=item.notes,
                created_by=request.user,
            )

        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cancel(self, request, pk=None):
        item = self._locked_item(pk)
        if item.status == "completed":
            raise ValidationError({"status": "Completed maintenance cannot be cancelled."})
        if item.status != "cancelled":
            item.status = "cancelled"
            item.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(item).data)
