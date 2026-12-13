# Generated for Phase 2C financial position snapshots.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0029_asset_register"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FinancialPositionSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("as_of_date", models.DateField()),
                ("cash_balance", models.PositiveBigIntegerField()),
                ("note", models.CharField(blank=True, default="", max_length=300)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="financial_position_snapshots", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-as_of_date", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="financialpositionsnapshot",
            constraint=models.UniqueConstraint(fields=("owner", "as_of_date"), name="uniq_owner_fin_position_date"),
        ),
        migrations.AddIndex(
            model_name="financialpositionsnapshot",
            index=models.Index(fields=["owner", "as_of_date"], name="fleet_finpos_owner_date"),
        ),
    ]
