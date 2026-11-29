from django.db import migrations, models


def move_vifaa_to_mengineyo(apps, schema_editor):
    PersonalDebt = apps.get_model("fleet", "PersonalDebt")
    PersonalDebt.objects.filter(category="vifaa").update(category="mengineyo")


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0016_personal_debts"),
    ]

    operations = [
        migrations.RunPython(move_vifaa_to_mengineyo, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="personaldebt",
            name="category",
            field=models.CharField(
                choices=[
                    ("service", "Madeni ya Service"),
                    ("serikali", "Malipo ya Serikali"),
                    ("fundi", "Madeni ya Fundi"),
                    ("mengineyo", "Madeni Mengineyo"),
                ],
                default="fundi",
                max_length=20,
                verbose_name="Aina",
            ),
        ),
        migrations.AlterField(
            model_name="personaldebt",
            name="creditor",
            field=models.CharField(max_length=120, verbose_name="Mdai (fundi/muuzaji/taasisi)"),
        ),
    ]
