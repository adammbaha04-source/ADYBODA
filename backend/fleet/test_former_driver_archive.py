from datetime import date

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import DriverPeriod, ManualLedgerEntry, Membership, PaymentRecord, Vehicle
from fleet.services import vehicle_debt

User = get_user_model()


class FormerDriverArchiveTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("archive_owner", password="secret123")
        self.manager_user = User.objects.create_user("archive_manager", password="secret123")
        self.manager = Membership.objects.create(
            user=self.manager_user, business_owner=self.owner, role="manager"
        )
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="U360-OLD", daily_target=16000, working_days_count=6
        )
        self.manager.vehicles.set([self.vehicle])
        self.driver_user = User.objects.create_user("archive_driver", password="secret123")
        self.driver = Membership.objects.create(
            user=self.driver_user, business_owner=self.owner, role="driver", phone="0711000000"
        )
        self.driver.vehicles.set([self.vehicle])
        self.period = DriverPeriod.objects.create(
            vehicle=self.vehicle, membership=self.driver, driver_name="Juma",
            phone="0711000000", from_date=date(2026, 1, 1), to_date=date(2026, 1, 31)
        )

    def test_manual_debt_is_attributed_to_driver_active_on_entry_date(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post("/api/manual-entries/", {
            "vehicle": self.vehicle.id, "kind": "MANUAL_DEBT",
            "day": "2026-01-15", "amount": 25000, "note": "Kakopa"
        }, format="json")
        self.assertEqual(response.status_code, 201)
        entry = ManualLedgerEntry.objects.get(pk=response.data["id"])
        self.assertEqual(entry.driver_period_id, self.period.id)

    def test_former_driver_repayment_requires_and_uses_selected_period(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post("/api/manual-entries/", {
            "vehicle": self.vehicle.id, "kind": "MANUAL_PAYMENT",
            "day": "2026-02-05", "amount": 5000, "note": "Malipo",
            "driver_period": self.period.id
        }, format="json")
        self.assertEqual(response.status_code, 201)
        entry = ManualLedgerEntry.objects.get(pk=response.data["id"])
        self.assertEqual(entry.driver_period_id, self.period.id)

    def test_former_driver_repayment_does_not_reduce_new_driver_debt(self):
        new_period = DriverPeriod.objects.create(
            vehicle=self.vehicle, driver_name="Asha",
            from_date=date(2026, 2, 1)
        )
        ManualLedgerEntry.objects.create(
            vehicle=self.vehicle, driver_period=self.period, kind="MANUAL_DEBT",
            day=date(2026, 1, 15), amount=25000
        )
        ManualLedgerEntry.objects.create(
            vehicle=self.vehicle, driver_period=self.period, kind="MANUAL_PAYMENT",
            day=date(2026, 2, 5), amount=5000
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, driver_period=self.period, day=date(2026, 2, 6),
            payment_type="debt_payment", amount=7000
        )
        entries = vehicle_debt(self.vehicle, "2026-02")
        self.assertEqual(entries[-1].remaining_debt, 384000)
        self.assertNotEqual(new_period.id, self.period.id)

    def test_manual_debt_cannot_be_backdated_to_another_drivers_period(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post("/api/manual-entries/", {
            "vehicle": self.vehicle.id, "kind": "MANUAL_DEBT",
            "day": "2026-02-05", "amount": 25000,
            "driver_period": self.period.id
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ManualLedgerEntry.objects.exists())

    def test_owner_can_read_archive_but_manager_cannot(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get("/api/team/former-drivers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["driver_name"], "Juma")
        self.client.force_authenticate(self.manager_user)
        self.assertEqual(self.client.get("/api/team/former-drivers/").status_code, 403)
        self.client.force_authenticate(self.driver_user)
        self.assertEqual(self.client.get("/api/team/former-drivers/").status_code, 403)

    def test_archive_calculates_balance_for_that_driver_period(self):
        self.client.force_authenticate(self.owner)
        self.client.post("/api/manual-entries/", {
            "vehicle": self.vehicle.id, "kind": "MANUAL_DEBT",
            "day": "2026-01-15", "amount": 25000
        }, format="json")
        self.client.post("/api/manual-entries/", {
            "vehicle": self.vehicle.id, "kind": "MANUAL_PAYMENT",
            "day": "2026-02-05", "amount": 5000, "driver_period": self.period.id
        }, format="json")
        response = self.client.get("/api/team/former-drivers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["balance"], 404000)
        self.assertEqual(response.data[0]["payments"], 5000)

    def test_returning_driver_reuses_account_but_gets_a_new_work_period(self):
        self.client.force_authenticate(self.owner)
        self.client.delete(f"/api/team/{self.driver.id}/")
        response = self.client.post("/api/team/", {
            "username": "archive_driver", "password": "NewDriverPass123!",
            "role": "driver", "phone": "0711999999", "vehicles": [self.vehicle.id],
            "first_name": "Juma", "middle_name": "Amani", "last_name": "Mussa",
            "identity_type": "nida", "identity_number": "NIDA-12345",
            "residence": "Tunduru", "has_family": False,
            "witness_name": "Asha Mussa", "witness_phone": "0712",
            "witness_nida": "NIDA-67890", "witness_residence": "Tunduru",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.driver.refresh_from_db()
        self.driver_user.refresh_from_db()
        self.assertTrue(self.driver.is_active)
        self.assertTrue(self.driver_user.is_active)
        new_period = self.client.post("/api/driver-periods/", {
            "vehicle": self.vehicle.id, "driver_name": "Juma",
            "phone": "0711999999", "from_date": "2026-02-01"
        }, format="json")
        self.assertEqual(new_period.status_code, 201)
        self.assertEqual(DriverPeriod.objects.filter(membership=self.driver).count(), 2)
        self.assertTrue(DriverPeriod.objects.get(pk=self.period.id).to_date)

    def test_archiving_team_account_preserves_membership_and_period(self):
        self.client.force_authenticate(self.owner)
        response = self.client.delete(f"/api/team/{self.driver.id}/")
        self.assertEqual(response.status_code, 204)
        self.driver.refresh_from_db()
        self.driver_user.refresh_from_db()
        self.assertFalse(self.driver.is_active)
        self.assertFalse(self.driver_user.is_active)
        self.assertTrue(DriverPeriod.objects.filter(pk=self.period.id).exists())
