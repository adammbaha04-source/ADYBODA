from datetime import date

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import (
    InsuranceRecord,
    ManualLedgerEntry,
    PaymentRecord,
    ServiceRecord,
    TyreRecord,
    Vehicle,
)

User = get_user_model()


class VehicleFinancialRecordIsolationTests(APITestCase):
    """Financial/operational records must remain inside their vehicle owner's boundary."""

    def setUp(self):
        self.owner_a = User.objects.create_user(
            "vehicle_finance_owner_a", password="Strong-Test-Pass-2026!"
        )
        self.owner_b = User.objects.create_user(
            "vehicle_finance_owner_b", password="Strong-Test-Pass-2026!"
        )
        self.vehicle_a = Vehicle.objects.create(
            owner=self.owner_a, name="VFA-01", daily_target=16000, working_days_count=6
        )
        self.vehicle_b = Vehicle.objects.create(
            owner=self.owner_b, name="VFB-01", daily_target=16000, working_days_count=6
        )
        self.foreign_records = [
            (
                "manual-entries",
                ManualLedgerEntry.objects.create(
                    vehicle=self.vehicle_b, kind="MANUAL_DEBT",
                    day=date(2026, 12, 1), amount=25000,
                ),
                {"amount": 1},
            ),
            (
                "payment-records",
                PaymentRecord.objects.create(
                    vehicle=self.vehicle_b, day=date(2026, 12, 2),
                    payment_type="TRA", amount=30000,
                ),
                {"amount": 1},
            ),
            (
                "service-records",
                ServiceRecord.objects.create(
                    vehicle=self.vehicle_b, day=date(2026, 12, 3),
                    tool="Oil service", count=1, unit_price=40000,
                ),
                {"unit_price": 1},
            ),
            (
                "tyre-records",
                TyreRecord.objects.create(
                    vehicle=self.vehicle_b, day=date(2026, 12, 4),
                    tyre_number="TY-01", amount=50000,
                ),
                {"amount": 1},
            ),
            (
                "insurance-records",
                InsuranceRecord.objects.create(
                    vehicle=self.vehicle_b, day=date(2026, 12, 5),
                    insurance_type="Comprehensive", amount=60000,
                ),
                {"amount": 1},
            ),
        ]

    def test_owner_cannot_list_foreign_vehicle_financial_records(self):
        self.client.force_authenticate(self.owner_a)
        for endpoint, record, _ in self.foreign_records:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(f"/api/{endpoint}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, [])

    def test_owner_cannot_read_update_or_delete_foreign_financial_records(self):
        self.client.force_authenticate(self.owner_a)
        for endpoint, record, changes in self.foreign_records:
            with self.subTest(endpoint=endpoint):
                detail_url = f"/api/{endpoint}/{record.id}/"
                self.assertEqual(self.client.get(detail_url).status_code, 404)
                self.assertEqual(
                    self.client.patch(detail_url, changes, format="json").status_code,
                    404,
                )
                self.assertEqual(self.client.delete(detail_url).status_code, 404)
                record.refresh_from_db()
                for field, value in changes.items():
                    self.assertNotEqual(getattr(record, field), value)

    def test_owner_cannot_filter_foreign_vehicle_financial_records(self):
        self.client.force_authenticate(self.owner_a)
        for endpoint, record, _ in self.foreign_records:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(
                    f"/api/{endpoint}/", {"vehicle": self.vehicle_b.id}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, [])
