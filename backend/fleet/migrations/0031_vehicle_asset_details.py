# Generated for automatic vehicle asset registration.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0030_financial_position_snapshot"),
    ]

    operations = [
        migrations.AddField(
            model_name="vehicle",
            name="colour",
            field=models.CharField(blank=True, default="", max_length=30),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="engine_number",
            field=models.CharField(blank=True, default="", max_length=80),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="market_value",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
    ]
