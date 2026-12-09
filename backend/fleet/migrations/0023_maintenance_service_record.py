from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0022_maintenance_schedule"),
    ]

    operations = [
        migrations.AddField(
            model_name="maintenanceschedule",
            name="service_record",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="maintenance_schedule", to="fleet.servicerecord",
            ),
        ),
    ]
