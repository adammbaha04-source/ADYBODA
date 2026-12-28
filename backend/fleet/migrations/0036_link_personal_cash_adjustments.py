from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0035_link_cash_adjustments_to_assets"),
    ]

    operations = [
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="matched_personal_expense",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="financial_position_adjustments",
                to="fleet.personalexpense",
            ),
        ),
    ]
