from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0026_googleidentity"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="onboarding_complete",
            field=models.BooleanField(default=True),
        ),
    ]
