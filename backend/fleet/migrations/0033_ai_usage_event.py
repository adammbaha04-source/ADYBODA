from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0032_vehicle_fleet_dates"),
    ]

    operations = [
        migrations.CreateModel(
            name="AiUsageEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("feature", models.CharField(db_index=True, max_length=32)),
                ("model", models.CharField(max_length=100)),
                ("status", models.CharField(choices=[("success", "Success"), ("rate_limited", "Rate limited"), ("http_error", "HTTP error"), ("network_error", "Network error")], db_index=True, max_length=20)),
                ("http_status", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("prompt_tokens", models.PositiveIntegerField(default=0)),
                ("completion_tokens", models.PositiveIntegerField(default=0)),
                ("total_tokens", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.AddIndex(
            model_name="aiusageevent",
            index=models.Index(fields=["created_at", "status"], name="fleet_ai_usage_date_status"),
        ),
    ]
