from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0018_government_debts"),
    ]

    operations = [
        migrations.AddField(
            model_name="personaldebt",
            name="adjustment",
            field=models.IntegerField(default=0),
        ),
    ]
