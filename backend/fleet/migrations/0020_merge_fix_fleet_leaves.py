from django.db import migrations


class Migration(migrations.Migration):
    """
    Merge migration to resolve the conflicting leaf nodes in the fleet app:
      - 0018_payment_dates (branch from 0017_personal_debt_categories)
      - 0019_maegesho_adjustment (branch from 0018_government_debts)

    Place this file in backend/fleet/migrations/ and commit it.
    """

    dependencies = [
        ("fleet", "0018_payment_dates"),
        ("fleet", "0019_maegesho_adjustment"),
    ]

    operations = []
