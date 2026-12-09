# Additive migration: existing fleet and service records are untouched.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0021_budget_plan"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MaintenanceSchedule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=120)),
                ("category", models.CharField(choices=[
                    ("engine", "Engine maintenance"), ("oil", "Engine oil change"),
                    ("brakes", "Brake system"), ("tyres", "Tyres and wheels"),
                    ("electrical", "Electrical system"), ("suspension", "Suspension"),
                    ("transmission", "Clutch and transmission"),
                    ("inspection", "General inspection"), ("other", "Other repairs"),
                ], default="other", max_length=20)),
                ("scheduled_date", models.DateField(db_index=True)),
                ("repeat_type", models.CharField(choices=[
                    ("none", "One time"), ("weekly", "Weekly"),
                    ("monthly", "Monthly"), ("custom", "Custom interval"),
                ], default="none", max_length=10)),
                ("repeat_interval", models.PositiveSmallIntegerField(default=1)),
                ("estimated_cost", models.PositiveBigIntegerField(default=0)),
                ("actual_cost", models.PositiveBigIntegerField(blank=True, null=True)),
                ("mechanic", models.CharField(blank=True, default="", max_length=100)),
                ("notes", models.TextField(blank=True, default="")),
                ("status", models.CharField(choices=[
                    ("scheduled", "Scheduled"), ("in_progress", "In progress"),
                    ("completed", "Completed"), ("cancelled", "Cancelled"),
                ], db_index=True, default="scheduled", max_length=12)),
                ("completed_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="maintenance_schedules_created", to=settings.AUTH_USER_MODEL)),
                ("vehicle", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="maintenance_schedules", to="fleet.vehicle")),
            ],
            options={"ordering": ["scheduled_date", "id"]},
        ),
        migrations.AddIndex(
            model_name="maintenanceschedule",
            index=models.Index(fields=["vehicle", "scheduled_date"], name="fleet_maint_vehicle_date"),
        ),
        migrations.AddIndex(
            model_name="maintenanceschedule",
            index=models.Index(fields=["status", "scheduled_date"], name="fleet_maint_status_date"),
        ),
    ]
