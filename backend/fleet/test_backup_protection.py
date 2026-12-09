from unittest.mock import Mock

from django.test import SimpleTestCase

from fleet.r2_utils import list_backup_keys, verify_backup_object


class BackupProtectionTests(SimpleTestCase):
    def test_list_backup_keys_reads_all_pages_and_sorts_keys(self):
        client = Mock()
        paginator = Mock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "backups/adybajaj_2026-02.json.gz"}]},
            {
                "Contents": [
                    {"Key": "backups/adybajaj_2026-01.json.gz"},
                    {"Key": "backups/readme.txt"},
                ]
            },
        ]
        client.get_paginator.return_value = paginator

        keys = list_backup_keys(client, "test-bucket")

        self.assertEqual(
            keys,
            [
                "backups/adybajaj_2026-01.json.gz",
                "backups/adybajaj_2026-02.json.gz",
            ],
        )
        paginator.paginate.assert_called_once_with(
            Bucket="test-bucket", Prefix="backups/"
        )

    def test_verify_backup_object_checks_size_and_sha256_metadata(self):
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": 123,
            "Metadata": {"sha256": "abc123"},
        }

        self.assertTrue(
            verify_backup_object(client, "test-bucket", "backups/test.json.gz", 123, "abc123")
        )

    def test_verify_backup_object_rejects_size_mismatch(self):
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": 122,
            "Metadata": {"sha256": "abc123"},
        }

        with self.assertRaisesRegex(ValueError, "size mismatch"):
            verify_backup_object(client, "test-bucket", "backups/test.json.gz", 123, "abc123")

    def test_verify_backup_object_rejects_checksum_mismatch(self):
        client = Mock()
        client.head_object.return_value = {
            "ContentLength": 123,
            "Metadata": {"sha256": "wrong"},
        }

        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify_backup_object(client, "test-bucket", "backups/test.json.gz", 123, "abc123")
