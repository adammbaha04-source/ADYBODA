# Generated for Enterprise KPI Phase 1 data foundation.
import datetime
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_driver_periods(apps, schema_editor):
    DriverPeriod = apps.get_model("fleet", "DriverPeriod")
    Return = apps.get_model("fleet", "Return")
    vehicle_ids = DriverPeriod.objects.values_list("vehicle_id", flat=True).distinct()
    for vehicle_id in vehicle_ids:
        periods = list(DriverPeriod.objects.filter(vehicle_id=vehicle_id).order_by("from_date", "id"))
        for index, period in enumerate(periods):
            if index + 1 < len(periods):
                next_start = periods[index + 1].from_date
                inferred_end = next_start - datetime.timedelta(days=1)
                if period.to_date is None or period.to_date >= next_start:
                    period.to_date = inferred_end
                    period.save(update_fields=["to_date"])
        for record in Return.objects.filter(vehicle_id=vehicle_id, driver_period__isnull=True):
            matches = [
                p for p in periods
                if p.from_date <= record.day and (p.to_date is None or p.to_date >= record.day)
            ]
            if matches:
                record.driver_period_id = matches[-1].id
                record.driver_name_snapshot = matches[-1].driver_name
                record.save(update_fields=["driver_period", "driver_name_snapshot"])


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0027_userprofile_onboarding_complete"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="driverperiod",
            name="to_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="return",
            name="driver_period",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="returns",
                to="fleet.driverperiod",
            ),
        ),
        migrations.AddField(
            model_name="return",
            name="driver_name_snapshot",
            field=models.CharField(blank=True, default="", max_length=80),
        ),
        migrations.RunPython(
            code=backfill_driver_periods,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AddField(
            model_name="maintenanceschedule",
            name="maintenance_type",
            field=models.CharField(
                choices=[("preventive", "Preventive"), ("corrective", "Corrective"), ("unspecified", "Unspecified")],
                default="unspecified",
                max_length=12,
            ),
        ),
        migrations.CreateModel(
            name="DowntimeEvent",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("started_at", models.DateTimeField()),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("category", models.CharField(choices=[("breakdown", "Breakdown"), ("maintenance", "Maintenance"), ("accident", "Accident"), ("other", "Other")], max_length=16)),
                ("notes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("vehicle", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="downtime_events", to="fleet.vehicle")),
            ],
            options={"ordering": ["-started_at", "-id"]},
        ),
        migrations.AddIndex(
            model_name="downtimeevent",
            index=models.Index(fields=["vehicle", "started_at"], name="fleet_down_vehicle_start"),
        ),
        migrations.CreateModel(
            name="DriverReliabilityEvent",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_date", models.DateField()),
                ("event_type", models.CharField(choices=[("late_handover", "Late handover"), ("missed_collection", "Missed collection"), ("vehicle_incident", "Vehicle incident"), ("confirmed_breach", "Confirmed agreement breach")], max_length=24)),
                ("severity", models.CharField(choices=[("low", "Low"), ("medium", "Medium"), ("high", "High")], default="medium", max_length=8)),
                ("evidence", models.TextField()),
                ("status", models.CharField(choices=[("pending", "Pending"), ("confirmed", "Confirmed"), ("rejected", "Rejected")], default="pending", max_length=10)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("confirmed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="driver_events_confirmed", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="driver_events_created", to=settings.AUTH_USER_MODEL)),
                ("driver_period", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="reliability_events", to="fleet.driverperiod")),
            ],
            options={"ordering": ["-event_date", "-id"]},
        ),
        migrations.AddIndex(
            model_name="driverreliabilityevent",
            index=models.Index(fields=["driver_period", "event_date"], name="fleet_driver_event_date"),
        ),
        migrations.CreateModel(
            name="KPISetting",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kpi_code", models.CharField(max_length=48)),
                ("target_value", models.DecimalField(decimal_places=4, max_digits=14)),
                ("effective_from", models.DateField()),
                ("effective_to", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="kpi_settings", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["kpi_code", "-effective_from"],
                "unique_together": {("owner", "kpi_code", "effective_from")},
            },
        ),
    ]
