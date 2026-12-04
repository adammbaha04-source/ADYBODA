from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0017_personal_debt_categories"),
    ]

    operations = [
        migrations.AddField(
            model_name="paymentrecord",
            name="start_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="paymentrecord",
            name="end_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="paymentrecord",
            name="is_paid",
            field=models.BooleanField(default=True),
        ),
    ]
