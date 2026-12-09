from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0023_maintenance_service_record"),
    ]

    operations = [
        migrations.AddField(
            model_name="servicerecord",
            name="is_paid",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="source_service",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="generated_debts",
                to="fleet.servicerecord",
            ),
        ),
        migrations.AddField(
            model_name="debtpayment",
            name="source",
            field=models.CharField(
                choices=[
                    ("collection", "Business collection"),
                    ("owner_pocket", "Owner pocket"),
                    ("other", "Other source"),
                    ("unspecified", "Unspecified"),
                ],
                default="unspecified",
                max_length=20,
            ),
        ),
    ]
