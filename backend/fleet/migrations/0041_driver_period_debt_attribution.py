from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0040_business_logo"),
    ]

    operations = [
        migrations.AddField(
            model_name="driverperiod",
            name="membership",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="driver_periods", to="fleet.membership"),
        ),
        migrations.AddField(
            model_name="manualledgerentry",
            name="driver_period",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="manual_entries", to="fleet.driverperiod"),
        ),
        migrations.AddField(
            model_name="paymentrecord",
            name="driver_period",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="payment_records", to="fleet.driverperiod"),
        ),
        migrations.AddField(
            model_name="membership",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
    ]
