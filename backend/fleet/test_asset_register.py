from datetime import date
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from fleet.models import AssetRecord, Vehicle

User = get_user_model()


class AssetRegisterTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("assetboss", password="secret")
        self.other = User.objects.create_user("assetother", password="secret")
        self.vehicle = Vehicle.objects.create(owner=self.owner, name="Bajaj 01", daily_target=16000, working_days_count=6)
        self.foreign_vehicle = Vehicle.objects.create(owner=self.other, name="Bajaj X", daily_target=16000, working_days_count=6)
        self.client.force_authenticate(self.owner)

    def payload(self, **overrides):
        data = {
            "name": "Bajaj 01",
            "category": "vehicle",
            "vehicle": self.vehicle.id,
            "asset_code": "T123ABC",
            "acquisition_date": "2024-01-01",
            "acquisition_cost": 6000000,
            "residual_value": 600000,
            "useful_life_months": 60,
            "depreciation_method": "straight_line",
        }
        data.update(overrides)
        return data

    def test_owner_can_register_asset_linked_to_existing_vehicle(self):
        response = self.client.post("/api/assets/", self.payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["vehicle"], self.vehicle.id)
        self.assertEqual(response.data["book_value"], AssetRecord.objects.get().book_value())

    def test_foreign_vehicle_cannot_be_linked(self):
        response = self.client.post("/api/assets/", self.payload(vehicle=self.foreign_vehicle.id), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("vehicle", response.data)

    def test_residual_value_cannot_exceed_acquisition_cost(self):
        response = self.client.post("/api/assets/", self.payload(residual_value=7000000), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("residual_value", response.data)

    def test_straight_line_requires_useful_life(self):
        response = self.client.post("/api/assets/", self.payload(useful_life_months=None), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("useful_life_months", response.data)

    def test_asset_book_value_respects_residual_floor(self):
        asset = AssetRecord.objects.create(
            owner=self.owner, name="Generator", category="equipment",
            acquisition_date=date(2020, 1, 1), acquisition_cost=1200000,
            residual_value=200000, useful_life_months=12, depreciation_method="straight_line",
        )
        self.assertEqual(asset.book_value(date(2022, 1, 1)), 200000)

    def test_asset_records_are_private_to_owner(self):
        self.client.force_authenticate(self.other)
        response = self.client.get("/api/assets/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_manager_cannot_access_asset_register(self):
        from fleet.models import Membership
        manager = User.objects.create_user("assetmanager", password="secret")
        Membership.objects.create(user=manager, business_owner=self.owner, role="manager")
        self.client.force_authenticate(manager)
        self.assertEqual(self.client.get("/api/assets/").status_code, 403)
