from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0042_membership_driver_registration_profile"),
    ]

    operations = [
        migrations.AddField(
            model_name="membership",
            name="manager_profile",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="linked_driver_accounts", to="fleet.membership",
            ),
        ),
    ]
