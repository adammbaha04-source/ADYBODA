from django.db import migrations, models


def copy_asset_dates_to_vehicles(apps, schema_editor):
    Vehicle = apps.get_model("fleet", "Vehicle")
    AssetRecord = apps.get_model("fleet", "AssetRecord")
    for asset in AssetRecord.objects.filter(vehicle__isnull=False).iterator():
        values = {"fleet_entry_date": asset.acquisition_date}
        if asset.status == "disposed":
            values["fleet_exit_date"] = asset.disposed_date
        Vehicle.objects.filter(pk=asset.vehicle_id).update(**values)


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0031_vehicle_asset_details"),
    ]

    operations = [
        migrations.AddField(
            model_name="vehicle",
            name="fleet_entry_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="vehicle",
            name="fleet_exit_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RunPython(copy_asset_dates_to_vehicles, migrations.RunPython.noop),
    ]
