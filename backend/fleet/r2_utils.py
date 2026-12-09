"""Shared Cloudflare R2 backup helpers."""
from botocore.exceptions import BotoCoreError, ClientError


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
    """Confirm the uploaded object size and SHA-256 metadata."""
    response = client.head_object(Bucket=bucket, Key=key)
    actual_size = response.get("ContentLength")
    metadata = response.get("Metadata") or {}
    actual_sha256 = metadata.get("sha256")

    if actual_size != expected_size:
        raise ValueError(
            f"Uploaded backup size mismatch: expected {expected_size}, got {actual_size}"
        )
    if actual_sha256 != expected_sha256:
        raise ValueError("Uploaded backup SHA-256 metadata does not match")
    return True
