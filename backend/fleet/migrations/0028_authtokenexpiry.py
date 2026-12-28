from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("authtoken", "0001_initial"),
        ("fleet", "0027_userprofile_onboarding_complete"),
    ]

    operations = [
        migrations.CreateModel(
            name="AuthTokenExpiry",
            fields=[
                ("token", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    primary_key=True,
                    related_name="expiry",
                    serialize=False,
                    to="authtoken.token",
                )),
                ("expires_at", models.DateTimeField(db_index=True)),
            ],
        ),
    ]
