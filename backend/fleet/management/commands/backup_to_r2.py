"""Backup ya database kwenda Cloudflare R2.

Matumizi:  python manage.py backup_to_r2

Environment variables zinazohitajika (kwenye Render):
  R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET
"""
import gzip
import hashlib
import io
import os
from datetime import datetime, timezone

import boto3
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fleet.r2_utils import list_backup_keys, verify_backup_object

KEEP_LAST = 30  # hifadhi backup 30 za mwisho tu


class Command(BaseCommand):
    help = "Hifadhi nakala ya data (JSON, gzip) kwenye Cloudflare R2"

    def handle(self, *args, **options):
        needed = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
        missing = [k for k in needed if not os.environ.get(k)]
        if missing:
            raise CommandError("Hazipo env vars: " + ", ".join(missing))

        buf = io.StringIO()
        call_command(
            "dumpdata",
            "--natural-foreign",
            "--natural-primary",
            "--exclude=contenttypes",
            "--exclude=auth.permission",
            "--exclude=sessions",
            "--exclude=admin.logentry",
            stdout=buf,
        )
        data = gzip.compress(buf.getvalue().encode("utf-8"))
        digest = hashlib.sha256(data).hexdigest()

        client = boto3.client(
            "s3",
            endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
        )
        bucket = os.environ["R2_BUCKET"]
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
        key = f"backups/adybajaj_{stamp}.json.gz"

        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            Metadata={"sha256": digest},
        )

        # Hakikisha object imefika R2 nzima kabla ya kusafisha backups za zamani.
        try:
            verify_backup_object(client, bucket, key, len(data), digest)
        except Exception as exc:
            raise CommandError(
                f"Backup upload verification failed for {key}; old backups were preserved. "
                f"Reason: {exc}"
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Backup imehifadhiwa na kuthibitishwa: {key} ({len(data)} bytes)"
            )
        )

        # Pagination inahakikisha retention inahesabu backups zote, si ukurasa wa kwanza tu.
        keys = list_backup_keys(client, bucket)
        for old in keys[:-KEEP_LAST]:
            client.delete_object(Bucket=bucket, Key=old)
