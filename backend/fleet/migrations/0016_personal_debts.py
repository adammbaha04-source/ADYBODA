import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("fleet", "0015_vehicle_debt_limit"),
    ]

    operations = [
        migrations.CreateModel(
            name="PersonalDebt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("creditor", models.CharField(max_length=120, verbose_name="Mdai (fundi/muuzaji)")),
                ("vehicle_plate", models.CharField(blank=True, max_length=20, verbose_name="Gari")),
                (
                    "category",
                    models.CharField(
                        choices=[("service", "Service"), ("fundi", "Fundi"), ("vifaa", "Vifaa")],
                        default="fundi",
                        max_length=20,
                        verbose_name="Aina",
                    ),
                ),
                ("description", models.CharField(blank=True, max_length=255, verbose_name="Maelezo")),
                ("amount", models.PositiveIntegerField(verbose_name="Kiasi (TSh)")),
                ("date_incurred", models.DateField(verbose_name="Tarehe ya deni")),
                (
                    "due_date",
                    models.DateField(blank=True, null=True, verbose_name="Tarehe ya mwisho ya kulipa"),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "owner",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="personal_debts",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-date_incurred", "-id"],
            },
        ),
        migrations.CreateModel(
            name="DebtPayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.PositiveIntegerField(verbose_name="Kiasi kilicholipwa (TSh)")),
                ("paid_on", models.DateField(verbose_name="Tarehe ya malipo")),
                ("note", models.CharField(blank=True, max_length=255, verbose_name="Maelezo")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "debt",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="payments",
                        to="fleet.personaldebt",
                    ),
                ),
            ],
            options={
                "ordering": ["paid_on", "id"],
            },
        ),
    ]
