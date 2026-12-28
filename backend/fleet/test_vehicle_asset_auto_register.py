from datetime import date
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from fleet.models import AssetRecord, Vehicle

User = get_user_model()


class VehicleAssetAutoRegisterTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("vehicleassetowner", password="secret")
        self.client.force_authenticate(self.owner)

    def payload(self, **overrides):
        data = {
            "name": "MC 123 ABC",
            "vehicle_type": "Bajaj",
            "daily_target": 16000,
            "working_days_count": 6,
            "colour": "Njano",
            "engine_number": "ENG-123456",
            "market_value": 6500000,
            "acquisition_date": "2025-01-10",
            "acquisition_cost": 8000000,
            "residual_value": 600000,
            "useful_life_months": 60,
            "depreciation_method": "straight_line",
        }
        data.update(overrides)
        return data

    def test_vehicle_creation_registers_one_linked_asset(self):
        response = self.client.post("/api/vehicles/", self.payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        vehicle = Vehicle.objects.get(owner=self.owner, name="MC 123 ABC")
        asset = AssetRecord.objects.get(owner=self.owner, vehicle=vehicle)
        self.assertEqual(asset.acquisition_cost, 8000000)
        self.assertEqual(asset.acquisition_date, date(2025, 1, 10))
        self.assertEqual(response.data["colour"], "Njano")
        self.assertEqual(response.data["engine_number"], "ENG-123456")
        self.assertEqual(response.data["market_value"], 6500000)
        self.assertEqual(AssetRecord.objects.filter(vehicle=vehicle).count(), 1)

    def test_vehicle_rejects_purchase_price_without_purchase_date(self):
        payload = self.payload()
        payload.pop("acquisition_date")
        response = self.client.post("/api/vehicles/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Vehicle.objects.filter(owner=self.owner).exists())

    def test_vehicle_rejects_residual_value_above_purchase_price(self):
        response = self.client.post("/api/vehicles/", self.payload(residual_value=9000000), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Vehicle.objects.filter(owner=self.owner).exists())


    def test_profit_funded_vehicle_records_invested_profit_amount(self):
        response = self.client.post("/api/vehicles/", self.payload(
            capital_source="profit", profit_invested_amount=5000000,
        ), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        vehicle = Vehicle.objects.get(owner=self.owner, name="MC 123 ABC")
        self.assertEqual(vehicle.capital_source, "profit")
        self.assertEqual(vehicle.profit_invested_amount, 5000000)

    def test_profit_investment_cannot_exceed_vehicle_purchase_price(self):
        response = self.client.post("/api/vehicles/", self.payload(
            capital_source="profit", profit_invested_amount=9000000,
        ), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Vehicle.objects.filter(owner=self.owner).exists())

    def test_legacy_vehicle_without_asset_payload_remains_supported(self):
        response = self.client.post("/api/vehicles/", {
            "name": "MC 999 XYZ", "vehicle_type": "Bajaj",
            "daily_target": 16000, "working_days_count": 6,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        vehicle = Vehicle.objects.get(name="MC 999 XYZ")
        self.assertFalse(AssetRecord.objects.filter(vehicle=vehicle).exists())
