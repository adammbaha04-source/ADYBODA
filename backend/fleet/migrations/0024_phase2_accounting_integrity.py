from django.db import migrations, models
import django.db.models.deletion


def reconcile_legacy_service_debts(apps, schema_editor):
    ServiceRecord = apps.get_model("fleet", "ServiceRecord")
    PersonalDebt = apps.get_model("fleet", "PersonalDebt")
    for service in ServiceRecord.objects.filter(is_paid=True).iterator():
        matches = PersonalDebt.objects.filter(
            owner_id=service.vehicle.owner_id,
            vehicle_id=service.vehicle_id,
            category="service",
            date_incurred=service.day,
            amount=service.count * service.unit_price,
            description=service.tool,
            source_service__isnull=True,
        )
        # Only link an exact, unique match. Ambiguous legacy records are left untouched.
        if matches.count() == 1:
            debt = matches.first()
            debt.source_service_id = service.pk
            debt.save(update_fields=["source_service"])
            service.is_paid = False
            service.save(update_fields=["is_paid"])

    # Government liabilities are normally paid in full; daily parking supports installments.
    PersonalDebt.objects.filter(category="serikali").exclude(gov_type="maegesho").update(allow_partial=False)


class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0023_maintenance_service_record"),
    ]

    operations = [
        migrations.AddField(
            model_name="servicerecord",
            name="is_paid",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="personaldebt",
            name="source_service",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="generated_debts",
                to="fleet.servicerecord",
            ),
        ),
        migrations.AddField(
            model_name="debtpayment",
            name="source",
            field=models.CharField(
                choices=[
                    ("collection", "Business collection"),
                    ("owner_pocket", "Owner pocket"),
                    ("other", "Other source"),
                    ("unspecified", "Unspecified"),
                ],
                default="unspecified",
                max_length=20,
            ),
        ),
        migrations.RunPython(reconcile_legacy_service_debts, migrations.RunPython.noop),
    ]
