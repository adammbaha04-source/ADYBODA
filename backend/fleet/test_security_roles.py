from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import Membership, Vehicle

User = get_user_model()


class RolePermissionRegressionTests(APITestCase):
    """Verify that Manager and Driver privileges stay below Owner privileges."""

    def setUp(self):
        self.owner = User.objects.create_user(
            "role_owner", password="Strong-Test-Pass-2026!"
        )
        self.manager = User.objects.create_user(
            "role_manager", password="Strong-Test-Pass-2026!"
        )
        self.driver = User.objects.create_user(
            "role_driver", password="Strong-Test-Pass-2026!"
        )
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="ROLE-01", daily_target=16000,
            working_days_count=6,
        )
        self.manager_membership = Membership.objects.create(
            user=self.manager, business_owner=self.owner, role="manager"
        )
        self.manager_membership.vehicles.set([self.vehicle])
        self.driver_membership = Membership.objects.create(
            user=self.driver, business_owner=self.owner, role="driver"
        )
        self.driver_membership.vehicles.set([self.vehicle])

    def authenticate_as(self, user):
        self.client.force_authenticate(user=user)

    def test_manager_can_update_only_an_assigned_vehicle(self):
        self.authenticate_as(self.manager)
        response = self.client.patch(
            f"/api/vehicles/{self.vehicle.id}/",
            {"name": "ROLE-01-UPDATED"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.name, "ROLE-01-UPDATED")
        self.assertEqual(self.vehicle.owner_id, self.owner.id)

    def test_manager_cannot_create_or_delete_vehicles(self):
        self.authenticate_as(self.manager)
        create_response = self.client.post(
            "/api/vehicles/",
            {"name": "ROLE-02", "daily_target": 16000, "working_days_count": 6},
            format="json",
        )
        delete_response = self.client.delete(f"/api/vehicles/{self.vehicle.id}/")
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.assertTrue(Vehicle.objects.filter(pk=self.vehicle.pk).exists())

    def test_driver_cannot_create_update_or_delete_vehicles(self):
        self.authenticate_as(self.driver)
        create_response = self.client.post(
            "/api/vehicles/",
            {"name": "ROLE-03", "daily_target": 16000, "working_days_count": 6},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/vehicles/{self.vehicle.id}/", {"name": "HIJACKED"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/vehicles/{self.vehicle.id}/")
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.name, "ROLE-01")

    def test_manager_cannot_manage_team_members(self):
        self.authenticate_as(self.manager)
        response = self.client.get("/api/team/")
        self.assertEqual(response.status_code, 403)

    def test_driver_cannot_manage_team_members(self):
        self.authenticate_as(self.driver)
        response = self.client.get("/api/team/")
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_read_or_change_owner_budget(self):
        self.authenticate_as(self.manager)
        read_response = self.client.get("/api/budgets/?month=2026-12")
        write_response = self.client.post(
            "/api/budgets/",
            {"month": "2026-12", "scope": "business", "category": "service", "amount": 50000},
            format="json",
        )
        self.assertEqual(read_response.status_code, 403)
        self.assertEqual(write_response.status_code, 403)

    def test_driver_cannot_read_or_change_owner_budget(self):
        self.authenticate_as(self.driver)
        read_response = self.client.get("/api/budgets/?month=2026-12")
        write_response = self.client.post(
            "/api/budgets/",
            {"month": "2026-12", "scope": "business", "category": "service", "amount": 50000},
            format="json",
        )
        self.assertEqual(read_response.status_code, 403)
        self.assertEqual(write_response.status_code, 403)

    def test_manager_and_driver_cannot_create_owner_assets(self):
        payload = {
            "name": "Restricted asset",
            "category": "equipment",
            "acquisition_date": "2026-12-01",
            "acquisition_cost": 100000,
        }
        for user in (self.manager, self.driver):
            self.authenticate_as(user)
            response = self.client.post("/api/assets/", payload, format="json")
            self.assertEqual(response.status_code, 403)
        self.assertFalse(self.owner.asset_records.exists())

    def test_manager_and_driver_cannot_create_owner_kpi_settings(self):
        payload = {"kpi_code": "test_kpi", "effective_from": "2026-12-01", "target": 100}
        for user in (self.manager, self.driver):
            self.authenticate_as(user)
            response = self.client.post("/api/kpi-settings/", payload, format="json")
            self.assertEqual(response.status_code, 403)
        from fleet.models import KPISetting
        self.assertFalse(KPISetting.objects.filter(owner=self.owner).exists())
