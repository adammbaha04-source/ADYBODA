from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0024_phase2_accounting_integrity"),
    ]

    operations = [
        migrations.AlterField(
            model_name="personaldebt",
            name="allow_partial",
            field=models.BooleanField(default=False),
        ),
    ]
