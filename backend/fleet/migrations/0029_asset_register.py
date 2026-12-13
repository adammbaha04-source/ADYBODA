# Generated for the Phase 2B owner asset register.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0028_enterprise_kpi_foundation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AssetRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("category", models.CharField(choices=[("vehicle", "Chombo"), ("equipment", "Vifaa"), ("property", "Majengo/Ardhi"), ("other", "Mali nyingine")], max_length=16)),
                ("asset_code", models.CharField(blank=True, default="", max_length=40)),
                ("acquisition_date", models.DateField()),
                ("acquisition_cost", models.PositiveBigIntegerField()),
                ("residual_value", models.PositiveBigIntegerField(default=0)),
                ("useful_life_months", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("depreciation_method", models.CharField(choices=[("straight_line", "Straight line"), ("none", "No depreciation")], default="straight_line", max_length=16)),
                ("status", models.CharField(choices=[("active", "Active"), ("disposed", "Disposed")], default="active", max_length=10)),
                ("disposed_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="asset_records", to=settings.AUTH_USER_MODEL)),
                ("vehicle", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="asset_record", to="fleet.vehicle")),
            ],
            options={"ordering": ["-acquisition_date", "name"]},
        ),
        migrations.AddIndex(
            model_name="assetrecord",
            index=models.Index(fields=["owner", "category", "status"], name="fleet_asset_owner_status"),
        ),
    ]
