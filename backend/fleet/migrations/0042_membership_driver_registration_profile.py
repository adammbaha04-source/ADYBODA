from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0041_driver_period_debt_attribution"),
    ]

    operations = [
        migrations.AddField("membership", "first_name", models.CharField(blank=True, default="", max_length=80)),
        migrations.AddField("membership", "middle_name", models.CharField(blank=True, default="", max_length=80)),
        migrations.AddField("membership", "last_name", models.CharField(blank=True, default="", max_length=80)),
        migrations.AddField("membership", "identity_type", models.CharField(blank=True, choices=[("nida", "NIDA"), ("licence", "Leseni")], default="", max_length=12)),
        migrations.AddField("membership", "identity_number", models.CharField(blank=True, default="", max_length=40)),
        migrations.AddField("membership", "residence", models.CharField(blank=True, default="", max_length=160)),
        migrations.AddField("membership", "has_family", models.BooleanField(blank=True, null=True)),
        migrations.AddField("membership", "witness_name", models.CharField(blank=True, default="", max_length=160)),
        migrations.AddField("membership", "witness_phone", models.CharField(blank=True, default="", max_length=20)),
        migrations.AddField("membership", "witness_nida", models.CharField(blank=True, default="", max_length=40)),
        migrations.AddField("membership", "witness_residence", models.CharField(blank=True, default="", max_length=160)),
    ]
