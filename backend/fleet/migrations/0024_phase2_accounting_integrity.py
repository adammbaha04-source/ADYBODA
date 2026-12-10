from django.db import migrations, models
import django.db.models.deletion


def reconcile_legacy_service_debts(apps, schema_editor):
    ServiceRecord = apps.get_model("fleet", "ServiceRecord")
    PersonalDebt = apps.get_model("fleet", "PersonalDebt")

    seen = set()
    legacy_debts = PersonalDebt.objects.filter(
        category="service", source_service__isnull=True
    ).order_by("pk")
    for debt in legacy_debts.iterator():
        if debt.pk in seen or not debt.vehicle_id:
            continue
        candidate_services = [
            service for service in ServiceRecord.objects.filter(
                vehicle_id=debt.vehicle_id, day=debt.date_incurred,
                tool=debt.description, is_paid=True,
            ).order_by("pk")
            if service.count * service.unit_price == debt.amount
        ]
        candidate_debts = list(PersonalDebt.objects.filter(
            owner_id=debt.owner_id, vehicle_id=debt.vehicle_id,
            category="service", date_incurred=debt.date_incurred,
            amount=debt.amount, description=debt.description,
            source_service__isnull=True,
        ).order_by("pk"))
        # Identical legacy rows can be paired by count and primary-key order:
        # each pair has the same date, amount and description, so totals remain exact.
        # If there are more debts than service rows, leave the group untouched.
        if candidate_services and len(candidate_debts) <= len(candidate_services):
            for debt_row, service_row in zip(candidate_debts, candidate_services):
                debt_row.source_service_id = service_row.pk
                debt_row.save(update_fields=["source_service"])
                service_row.is_paid = False
                service_row.save(update_fields=["is_paid"])
                seen.add(debt_row.pk)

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
