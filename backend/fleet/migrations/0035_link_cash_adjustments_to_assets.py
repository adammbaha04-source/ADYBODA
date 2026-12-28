from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0034_cumulative_cash_and_vehicle_funding"),
    ]

    operations = [
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="adjustment_amount",
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="matched_asset",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="financial_position_adjustments",
                to="fleet.assetrecord",
            ),
        ),
    ]
