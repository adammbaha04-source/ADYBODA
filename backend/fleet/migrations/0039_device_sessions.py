import uuid
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.db import migrations, models
import django.db.models.deletion


def grandfather_existing_tokens(apps, schema_editor):
    Token = apps.get_model("authtoken", "Token")
    AuthTokenExpiry = apps.get_model("fleet", "AuthTokenExpiry")
    expires_at = timezone.now() + timedelta(days=90)
    existing = AuthTokenExpiry.objects.values_list("token_id", flat=True)
    AuthTokenExpiry.objects.bulk_create([
        AuthTokenExpiry(token_id=token_id, expires_at=expires_at)
        for token_id in Token.objects.exclude(pk__in=existing).values_list("pk", flat=True)
    ], ignore_conflicts=True)

class Migration(migrations.Migration):
    dependencies = [
        ("fleet", "0038_authtokenexpiry"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeviceSession",
            fields=[
                ("session_id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("device_id", models.CharField(max_length=100, db_index=True)),
                ("device_name", models.CharField(max_length=120, blank=True, default="")),
                ("access_token_hash", models.CharField(max_length=64, unique=True)),
                ("refresh_token_hash", models.CharField(max_length=64, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("last_seen_at", models.DateTimeField(auto_now=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("refresh_expires_at", models.DateTimeField(db_index=True)),
                ("revoked_at", models.DateTimeField(null=True, blank=True, db_index=True)),
                ("user", models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.CASCADE, related_name="device_sessions")),
            ],
            options={"ordering": ["-last_seen_at"]},
        ),
        migrations.RunPython(grandfather_existing_tokens, migrations.RunPython.noop),
    ]
