from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0033_ai_usage_event"),
    ]

    operations = [
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="profit_baseline",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="adjustment_reason",
            field=models.CharField(blank=True, default="", max_length=30),
        ),
        migrations.AddField(
            model_name="financialpositionsnapshot",
            name="adjustment_note",
            field=models.CharField(blank=True, default="", max_length=300),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="capital_source",
            field=models.CharField(
                choices=[("profit", "Faida ya biashara"), ("loan", "Mkopo"), ("personal", "Akiba binafsi"), ("external", "Fedha za nje")],
                default="external",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="profit_invested_amount",
            field=models.PositiveBigIntegerField(default=0),
        ),
    ]
