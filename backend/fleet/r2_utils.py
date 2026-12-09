"""Shared Cloudflare R2 backup helpers."""
import hashlib

from django.core import serializers


def list_backup_keys(client, bucket):
    """Return every backup key in stable chronological (lexical) order."""
    paginator = client.get_paginator("list_objects_v2")
    keys = []
    for page in paginator.paginate(Bucket=bucket, Prefix="backups/"):
        keys.extend(
            item["Key"]
            for item in page.get("Contents", [])
            if item.get("Key", "").endswith(".json.gz")
        )
    return sorted(keys)


def verify_backup_object(client, bucket, key, expected_size, expected_sha256):
    """Verify uploaded backup size and the SHA-256 of its stored bytes."""
    response = client.head_object(Bucket=bucket, Key=key)
    actual_size = response.get("ContentLength")
    if actual_size != expected_size:
        raise ValueError(
            f"Uploaded backup size mismatch: expected {expected_size}, got {actual_size}"
        )

    stored = client.get_object(Bucket=bucket, Key=key)["Body"]
    digest = hashlib.sha256()
    if hasattr(stored, "iter_chunks"):
        for chunk in stored.iter_chunks(chunk_size=1024 * 1024):
            digest.update(chunk)
    else:
        digest.update(stored.read())

    if digest.hexdigest() != expected_sha256:
        raise ValueError("Uploaded backup SHA-256 checksum does not match")
    return True


def verify_backup_bytes(data, expected_sha256):
    """Verify downloaded bytes when a backup contains SHA-256 metadata.

    Returns False for legacy backups created before checksum metadata existed.
    """
    if not expected_sha256:
        return False
    actual_sha256 = hashlib.sha256(data).hexdigest()
    if actual_sha256 != expected_sha256:
        raise ValueError("Backup SHA-256 checksum does not match")
    return True


def validate_django_fixture(text):
    """Fully deserialize a Django JSON fixture before any destructive restore step."""
    try:
        objects = list(serializers.deserialize("json", text))
    except Exception as exc:
        raise ValueError(f"Invalid Django fixture: {exc}") from exc
    return len(objects)
