from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.access import role_of, vehicles_for
from fleet.models import Membership, Vehicle

User = get_user_model()


class DisabledMembershipIsolationTests(APITestCase):
    """Disabled staff accounts must not inherit Owner identity or data access."""

    def setUp(self):
        self.owner = User.objects.create_user(
            "disabled_owner", password="Strong-Test-Pass-2026!"
        )
        self.manager = User.objects.create_user(
            "disabled_manager", password="Strong-Test-Pass-2026!"
        )
        self.driver = User.objects.create_user(
            "disabled_driver", password="Strong-Test-Pass-2026!"
        )
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="DISABLED-01", daily_target=16000,
            working_days_count=6,
        )
        self.manager_membership = Membership.objects.create(
            user=self.manager, business_owner=self.owner, role="manager",
            is_active=False,
        )
        self.manager_membership.vehicles.set([self.vehicle])
        self.driver_membership = Membership.objects.create(
            user=self.driver, business_owner=self.owner, role="driver",
            is_active=False,
        )
        self.driver_membership.vehicles.set([self.vehicle])

    def test_disabled_manager_is_not_treated_as_owner(self):
        self.assertEqual(role_of(self.manager), "inactive")
        self.assertFalse(vehicles_for(self.manager).exists())

    def test_disabled_driver_is_not_treated_as_owner(self):
        self.assertEqual(role_of(self.driver), "inactive")
        self.assertFalse(vehicles_for(self.driver).exists())

    def test_disabled_staff_cannot_read_owner_vehicle(self):
        for user in (self.manager, self.driver):
            self.client.force_authenticate(user=user)
            list_response = self.client.get("/api/vehicles/")
            detail_response = self.client.get(f"/api/vehicles/{self.vehicle.id}/")
            self.assertEqual(list_response.status_code, 200)
            self.assertEqual(list_response.data, [])
            self.assertEqual(detail_response.status_code, 404)

    def test_disabled_staff_cannot_create_owner_asset(self):
        payload = {
            "name": "Restricted asset",
            "category": "equipment",
            "acquisition_date": "2026-12-01",
            "acquisition_cost": 100000,
        }
        for user in (self.manager, self.driver):
            self.client.force_authenticate(user=user)
            response = self.client.post("/api/assets/", payload, format="json")
            self.assertEqual(response.status_code, 403)
        self.assertFalse(self.owner.asset_records.exists())

    def test_disabled_staff_profile_is_not_presented_as_owner(self):
        for user in (self.manager, self.driver):
            self.client.force_authenticate(user=user)
            response = self.client.get("/api/me/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["role"], "inactive")
            self.assertEqual(response.data["business_owner"], "")
            self.assertEqual(response.data["business_name"], "")
            self.assertEqual(response.data["vehicles"], [])

    def test_disabled_staff_cannot_edit_profile(self):
        for user in (self.manager, self.driver):
            self.client.force_authenticate(user=user)
            response = self.client.patch(
                "/api/me/", {"business_name": "Hijacked business"}, format="json"
            )
            self.assertEqual(response.status_code, 403)
