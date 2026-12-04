from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0017_personal_debt_categories"),
    ]

    operations = [
        migrations.AddField(
            model_name="personaldebt",
            name="vehicle",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="personal_debts",
                to="fleet.vehicle",
            ),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="gov_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("tra", "TRA"),
                    ("bima", "Bima"),
                    ("maegesho", "Maegesho"),
                    ("wrong_parking", "Wrong Parking"),
                    ("police", "Police Fine"),
                ],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="active_from",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="daily_rate",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="accrue_from",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="allow_partial",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="source_insurance",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="generated_debts",
                to="fleet.insurancerecord",
            ),
        ),
        migrations.AddField(
            model_name="debtpayment",
            name="payment_record",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="debt_payments",
                to="fleet.paymentrecord",
            ),
        ),
        migrations.AddField(
            model_name="debtpayment",
            name="insurance_record",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="debt_payments",
                to="fleet.insurancerecord",
            ),
        ),
    ]
