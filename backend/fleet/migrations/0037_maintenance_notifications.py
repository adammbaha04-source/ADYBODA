from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0036_link_personal_cash_adjustments"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MaintenanceNotification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("upcoming", "Three days before"), ("due_today", "Due today"), ("overdue", "Overdue")], max_length=16)),
                ("event_date", models.DateField()),
                ("title", models.CharField(max_length=140)),
                ("body", models.CharField(max_length=300)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("maintenance", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="fleet.maintenanceschedule")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="maintenance_notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="maintenancenotification",
            constraint=models.UniqueConstraint(fields=("user", "maintenance", "kind", "event_date"), name="fleet_maint_notif_once"),
        ),
        migrations.AddIndex(
            model_name="maintenancenotification",
            index=models.Index(fields=["user", "read_at", "created_at"], name="fleet_notif_user_read"),
        ),
        migrations.CreateModel(
            name="PushSubscription",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("endpoint", models.TextField(unique=True)),
                ("p256dh", models.CharField(max_length=200)),
                ("auth", models.CharField(max_length=100)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="push_subscriptions", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-updated_at"]},
        ),
    ]
