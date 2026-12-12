from rest_framework import serializers
from fleet.models import MaintenanceSchedule


class MaintenanceScheduleSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="vehicle.name", read_only=True)

    class Meta:
        model = MaintenanceSchedule
        fields = [
            "id", "vehicle", "vehicle_name", "title", "category", "maintenance_type", "scheduled_date",
            "repeat_type", "repeat_interval", "estimated_cost", "actual_cost",
            "mechanic", "notes", "status", "completed_date", "service_record", "created_at", "updated_at",
        ]
        # State and accounting fields are changed only by dedicated backend actions.
        read_only_fields = [
            "vehicle", "status", "actual_cost", "completed_date", "service_record",
            "created_at", "updated_at",
        ]

    def validate(self, attrs):
        repeat_type = attrs.get("repeat_type", getattr(self.instance, "repeat_type", "none"))
        interval = attrs.get("repeat_interval", getattr(self.instance, "repeat_interval", 1))
        estimated_cost = attrs.get("estimated_cost", getattr(self.instance, "estimated_cost", 0))
        if repeat_type == "custom" and interval < 1:
            raise serializers.ValidationError({"repeat_interval": "Custom interval must be at least one."})
        if estimated_cost < 0:
            raise serializers.ValidationError({"estimated_cost": "Estimated cost cannot be negative."})
        return attrs
