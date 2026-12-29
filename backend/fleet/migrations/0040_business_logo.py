from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("fleet", "0039_device_sessions")]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="business_logo",
            field=models.TextField(blank=True),
        ),
    ]
