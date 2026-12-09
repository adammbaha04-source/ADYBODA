"""Shared Cloudflare R2 backup helpers."""
import hashlib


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
