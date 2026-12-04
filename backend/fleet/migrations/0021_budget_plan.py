from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0020_merge_fix_fleet_leaves"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BudgetPlan",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("month", models.CharField(max_length=7)),
                ("scope", models.CharField(choices=[("business", "Biashara"), ("personal", "Binafsi")], max_length=10)),
                ("category", models.CharField(max_length=30)),
                ("amount", models.PositiveBigIntegerField(default=0)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="budget_plans", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["scope", "category"],
                "unique_together": {("owner", "month", "scope", "category")},
            },
        ),
    ]
