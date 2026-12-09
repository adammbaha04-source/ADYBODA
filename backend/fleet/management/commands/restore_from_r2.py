"""Rudisha data kutoka nakala (backup) iliyopo Cloudflare R2.

Matumizi:
  python manage.py restore_from_r2 --list
  python manage.py restore_from_r2                (nakala ya mwisho)
  python manage.py restore_from_r2 --key backups/adybajaj_2026-11-08_123456.json.gz
  python manage.py restore_from_r2 --flush        (futa data ya sasa kwanza)

Env vars: R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET
"""
import gzip
import json
import os
import tempfile
import zlib

import boto3
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fleet.r2_utils import (
    list_backup_keys,
    validate_django_fixture,
    verify_backup_bytes,
)

def decode_backup(body):
    """Decompress a backup and reject truncated or invalid gzip/UTF-8 data."""
    try:
        return gzip.decompress(body).decode("utf-8")
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as exc:
        raise ValueError("Backup is not a complete gzip-compressed UTF-8 file") from exc


def restore_fixture(text, flush, command_runner):
    """Validate the complete fixture before optionally flushing current data."""
    try:
        fixture = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Backup is not valid UTF-8 JSON") from exc

    if not isinstance(fixture, list) or any(not isinstance(row, dict) for row in fixture):
        raise ValueError("Backup does not have the expected Django fixture list structure")

    # Django's deserializer checks model labels, fields and serialized values.
    # Consume the complete iterator before running the destructive flush command.
    validate_django_fixture(text)

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp.write(text.encode("utf-8"))
        path = tmp.name

    try:
        if flush:
            command_runner("flush", "--no-input")
        command_runner("loaddata", path)
    finally:
        os.remove(path)


class Command(BaseCommand):
    help = "Rudisha data kutoka backup ya Cloudflare R2"

    def add_arguments(self, parser):
        parser.add_argument("--key", default="latest", help="Jina la nakala, au 'latest' (chaguo-msingi)")
        parser.add_argument("--list", action="store_true", help="Onyesha nakala zilizopo tu")
        parser.add_argument("--flush", action="store_true", help="Futa data ya sasa kabla ya kurudisha")

    def handle(self, *args, **options):
        needed = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
        missing = [k for k in needed if not os.environ.get(k)]
        if missing:
            raise CommandError("Hazipo env vars: " + ", ".join(missing))

        client = boto3.client(
            "s3",
            endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
        )
        bucket = os.environ["R2_BUCKET"]
        keys = list_backup_keys(client, bucket)

        if options["list"]:
            for backup_key in keys:
                self.stdout.write(backup_key)
            self.stdout.write(f"Jumla: {len(keys)}")
            return

        if not keys:
            raise CommandError("Hakuna nakala kwenye R2.")

        key = keys[-1] if options["key"] == "latest" else options["key"]
        if key not in keys:
            raise CommandError(f"Nakala haijapatikana: {key}")

        self.stdout.write(f"Narudisha kutoka: {key}")
        response = client.get_object(Bucket=bucket, Key=key)
        body = response["Body"].read()

        # New backups carry SHA-256 metadata. Older backups remain restorable,
        # but are explicitly identified as legacy and still undergo full validation.
        expected_sha256 = response.get("Metadata", {}).get("sha256")
        try:
            checksum_verified = verify_backup_bytes(body, expected_sha256)
        except ValueError as exc:
            raise CommandError(f"Backup integrity check failed: {key}") from exc

        if not checksum_verified:
            self.stdout.write(
                self.style.WARNING(
                    "Tahadhari: backup hii ya zamani haina SHA-256 metadata; "
                    "inaendelea kukaguliwa muundo wake."
                )
            )

        try:
            text = decode_backup(body)
            restore_fixture(text, options["flush"], call_command)
        except ValueError as exc:
            raise CommandError(f"Nakala imeharibika au fixture si sahihi: {key}: {exc}") from exc

        self.stdout.write(self.style.SUCCESS("Data imerudishwa vizuri."))
