from hashlib import sha256
from unittest.mock import Mock

from django.test import SimpleTestCase

from fleet.management.commands.restore_from_r2 import decode_backup, restore_fixture
from fleet.r2_utils import (
    list_backup_keys,
    validate_django_fixture,
    verify_backup_bytes,
    verify_backup_object,
)


class FakeStreamingBody:
    def __init__(self, data):
        self.data = data

    def iter_chunks(self, chunk_size):
        for start in range(0, len(self.data), chunk_size):
            yield self.data[start:start + chunk_size]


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

    def test_verify_backup_object_checks_stored_bytes(self):
        client = Mock()
        data = b"verified backup bytes"
        client.head_object.return_value = {"ContentLength": len(data)}
        client.get_object.return_value = {"Body": FakeStreamingBody(data)}

        self.assertTrue(
            verify_backup_object(
                client, "test-bucket", "backups/test.json.gz", len(data), sha256(data).hexdigest()
            )
        )

    def test_verify_backup_object_rejects_size_mismatch(self):
        client = Mock()
        client.head_object.return_value = {"ContentLength": 2}

        with self.assertRaisesRegex(ValueError, "size mismatch"):
            verify_backup_object(client, "test-bucket", "backups/test.json.gz", 3, "abc")

        client.get_object.assert_not_called()

    def test_verify_backup_object_rejects_checksum_mismatch(self):
        client = Mock()
        data = b"wrong bytes"
        client.head_object.return_value = {"ContentLength": len(data)}
        client.get_object.return_value = {"Body": FakeStreamingBody(data)}

        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify_backup_object(client, "test-bucket", "backups/test.json.gz", len(data), "abc")

    def test_restore_verifies_downloaded_backup_checksum(self):
        data = b"backup contents"
        self.assertTrue(verify_backup_bytes(data, sha256(data).hexdigest()))

    def test_restore_rejects_downloaded_backup_checksum_mismatch(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify_backup_bytes(b"tampered backup", "not-the-real-checksum")

    def test_restore_allows_legacy_backup_without_checksum_metadata(self):
        self.assertFalse(verify_backup_bytes(b"legacy backup", None))

    def test_fixture_deserializer_rejects_unknown_model(self):
        invalid_fixture = '[{"model":"fleet.model_that_does_not_exist","pk":1,"fields":{}}]'
        with self.assertRaises(ValueError):
            validate_django_fixture(invalid_fixture)

    def test_invalid_fixture_never_runs_flush_or_loaddata(self):
        command_runner = Mock()
        invalid_fixture = '[{"model":"fleet.model_that_does_not_exist","pk":1,"fields":{}}]'

        with self.assertRaises(ValueError):
            restore_fixture(invalid_fixture, True, command_runner)

        command_runner.assert_not_called()

    def test_corrupt_gzip_is_rejected_before_restore(self):
        command_runner = Mock()

        with self.assertRaises(ValueError):
            text = decode_backup(b"not-a-gzip-file")
            restore_fixture(text, True, command_runner)

        command_runner.assert_not_called()

    def test_malformed_json_never_runs_flush_or_loaddata(self):
        command_runner = Mock()

        with self.assertRaises(ValueError):
            restore_fixture("{not-json", True, command_runner)

        command_runner.assert_not_called()

    def test_valid_empty_fixture_flushes_only_after_validation(self):
        command_runner = Mock()

        restore_fixture("[]", True, command_runner)

        self.assertEqual(command_runner.call_count, 2)
        self.assertEqual(command_runner.call_args_list[0].args, ("flush", "--no-input"))
        self.assertEqual(command_runner.call_args_list[1].args[0], "loaddata")
