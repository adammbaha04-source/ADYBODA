from datetime import date

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from fleet.models import Return, Vehicle

User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class CrossOwnerIsolationTests(APITestCase):
    """Regression tests for IDOR across separate business owners."""

    def setUp(self):
        self.owner_a = User.objects.create_user("security_owner_a", password="Strong-Test-Pass-2026!")
        self.owner_b = User.objects.create_user("security_owner_b", password="Strong-Test-Pass-2026!")
        self.vehicle_a = Vehicle.objects.create(
            owner=self.owner_a, name="A-01", daily_target=16000, working_days_count=6
        )
        self.vehicle_b = Vehicle.objects.create(
            owner=self.owner_b, name="B-01", daily_target=16000, working_days_count=6
        )
        self.return_b = Return.objects.create(
            vehicle=self.vehicle_b, day=date(2026, 12, 1), amount=25000
        )

    def test_owner_cannot_read_foreign_vehicle_by_changing_id(self):
        self.client.force_authenticate(self.owner_a)
        response = self.client.get(f"/api/vehicles/{self.vehicle_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_owner_cannot_update_or_delete_foreign_vehicle(self):
        self.client.force_authenticate(self.owner_a)

        response = self.client.patch(
            f"/api/vehicles/{self.vehicle_b.id}/",
            {"name": "HIJACKED"}, format="json",
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.delete(f"/api/vehicles/{self.vehicle_b.id}/")
        self.assertEqual(response.status_code, 404)

        self.vehicle_b.refresh_from_db()
        self.assertEqual(self.vehicle_b.name, "B-01")

    def test_owner_cannot_read_foreign_return_by_changing_id(self):
        self.client.force_authenticate(self.owner_a)
        response = self.client.get(f"/api/returns/{self.return_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_owner_cannot_update_or_delete_foreign_return(self):
        self.client.force_authenticate(self.owner_a)

        response = self.client.patch(
            f"/api/returns/{self.return_b.id}/",
            {"amount": 1}, format="json",
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.delete(f"/api/returns/{self.return_b.id}/")
        self.assertEqual(response.status_code, 404)

        self.return_b.refresh_from_db()
        self.assertEqual(self.return_b.amount, 25000)

    def test_foreign_vehicle_filter_does_not_disclose_returns(self):
        self.client.force_authenticate(self.owner_a)
        response = self.client.get("/api/returns/", {"vehicle": self.vehicle_b.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_report_rejects_foreign_vehicle_id(self):
        self.client.force_authenticate(self.owner_a)
        response = self.client.get(
            "/api/reports/",
            {"from": "2026-12", "to": "2026-12", "vehicle": self.vehicle_b.id},
        )
        self.assertEqual(response.status_code, 404)


    def test_manager_cannot_read_foreign_vehicle(self):
        from fleet.models import Membership

        manager = User.objects.create_user(
            "security_manager_a", password="Strong-Test-Pass-2026!"
        )
        membership = Membership.objects.create(
            user=manager, business_owner=self.owner_a, role="manager"
        )
        membership.vehicles.set([self.vehicle_a])

        self.client.force_authenticate(manager)
        response = self.client.get(f"/api/vehicles/{self.vehicle_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_driver_cannot_read_foreign_vehicle(self):
        from fleet.models import Membership

        driver = User.objects.create_user(
            "security_driver_a", password="Strong-Test-Pass-2026!"
        )
        membership = Membership.objects.create(
            user=driver, business_owner=self.owner_a, role="driver"
        )
        membership.vehicles.set([self.vehicle_a])

        self.client.force_authenticate(driver)
        response = self.client.get(f"/api/vehicles/{self.vehicle_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_returns_rejects_malformed_vehicle_filter(self):
        self.client.force_authenticate(self.owner_a)
        payloads = ["1 OR 1=1", "1' OR '1'='1", "1;SELECT 1", "abc"]
        for payload in payloads:
            with self.subTest(vehicle=payload):
                response = self.client.get("/api/returns/", {"vehicle": payload})
                self.assertEqual(response.status_code, 400)

    def test_maintenance_rejects_malformed_vehicle_filter(self):
        self.client.force_authenticate(self.owner_a)
        payloads = ["1 OR 1=1", "1' OR '1'='1", "1;SELECT 1", "abc"]
        for payload in payloads:
            with self.subTest(vehicle=payload):
                response = self.client.get("/api/maintenance/", {"vehicle": payload})
                self.assertEqual(response.status_code, 400)
