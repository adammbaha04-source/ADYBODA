from datetime import date
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from unittest.mock import patch

from fleet.models import AssetRecord, Membership, Return, Vehicle
from fleet.personal_debts import DebtPayment, PersonalDebt
from fleet.reports import build_report

User = get_user_model()


class FinancialPositionTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("fin_owner", password="test-password")
        self.other = User.objects.create_user("fin_other", password="test-password")
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="FP-01", daily_target=16000, working_days_count=6,
            market_value=6000000,
        )
        self.client.force_authenticate(self.owner)

    def test_owner_can_create_one_cash_snapshot_per_day(self):
        payload = {"as_of_date": "2026-11-30", "cash_balance": 1250000, "note": "Salio la biashara"}
        created = self.client.post("/api/financial-position/", payload, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        duplicate = self.client.post("/api/financial-position/", payload, format="json")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(self.client.patch(f"/api/financial-position/{created.data['id']}/", {"cash_balance": 900000}, format="json").status_code, 200)

    def test_snapshot_records_are_private_to_owner(self):
        self.client.post("/api/financial-position/", {"as_of_date": "2026-11-30", "cash_balance": 500000}, format="json")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/financial-position/").data, [])

    def test_manager_cannot_read_or_write_cash_snapshots(self):
        manager = User.objects.create_user("fin_manager", password="test-password")
        Membership.objects.create(user=manager, business_owner=self.owner, role="manager")
        self.client.force_authenticate(manager)
        self.assertEqual(self.client.get("/api/financial-position/").status_code, 403)
        self.assertEqual(self.client.post("/api/financial-position/", {"as_of_date": "2026-11-30", "cash_balance": 1}, format="json").status_code, 403)

    def test_summary_uses_asset_book_value_and_separates_unknown_maturity(self):
        AssetRecord.objects.create(
            owner=self.owner, name="Bajaj", category="vehicle", vehicle=self.vehicle,
            acquisition_date=date(2025, 1, 1), acquisition_cost=6000000,
            residual_value=600000, useful_life_months=60, depreciation_method="straight_line",
        )
        self.client.post("/api/financial-position/", {"as_of_date": "2026-11-30", "cash_balance": 1000000}, format="json")
        PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="fundi", amount=300000,
            date_incurred=date(2026, 1, 1), due_date=date(2027, 1, 1),
        )
        PersonalDebt.objects.create(
            owner=self.owner, creditor="Supplier", category="mengineyo", amount=200000,
            date_incurred=date(2026, 1, 1), due_date=None,
        )
        response = self.client.get("/api/financial-position/summary/?as_of=2026-11-30")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["cash_balance"], 1000000)
        self.assertEqual(response.data["fixed_assets_book_value"], 6000000)
        self.assertEqual(response.data["total_assets"], 7000000)
        self.assertEqual(response.data["current_liabilities"], 300000)
        self.assertEqual(response.data["unknown_maturity_liabilities"], 200000)
        self.assertEqual(response.data["total_liabilities"], 500000)
        self.assertEqual(response.data["current_assets"], 1000000)
        self.assertEqual(response.data["current_ratio"], 3.33)
        self.assertEqual(response.data["working_capital"], 700000)
        self.assertIsNotNone(response.data["owner_equity"])
        self.assertEqual(response.data["status"], "incomplete")

    def test_driver_manager_cannot_read_financial_position_summary(self):
        driver = User.objects.create_user("fin_driver", password="test-password")
        Membership.objects.create(user=driver, business_owner=self.owner, role="driver")
        self.client.force_authenticate(driver)
        self.assertEqual(self.client.get("/api/financial-position/summary/").status_code, 403)


    @patch("fleet.financial_position_api.build_report")
    def test_cash_uses_cumulative_profit_manual_adjustment_and_next_month_profit(self, mocked_report):
        def report(_owner, start, end):
            profit = 1000 if end == "2026-11" else 1500
            return {"totals": {"profit": profit}}
        mocked_report.side_effect = report
        self.vehicle.fleet_entry_date = date(2026, 11, 1)
        self.vehicle.capital_source = "profit"
        self.vehicle.profit_invested_amount = 400
        self.vehicle.save(update_fields=["fleet_entry_date", "capital_source", "profit_invested_amount"])
        Return.objects.create(vehicle=self.vehicle, day=date(2026, 11, 2), amount=1000)
        AssetRecord.objects.create(
            owner=self.owner, name="Generator", category="equipment",
            acquisition_date=date(2026, 11, 20), acquisition_cost=300,
            depreciation_method="none",
        )

        initial = self.client.get("/api/financial-position/summary/?as_of=2026-11-30")
        self.assertEqual(initial.status_code, 200, initial.data)
        self.assertEqual(initial.data["accumulated_profit"], 1000)
        self.assertEqual(initial.data["profit_invested_in_assets"], 400)
        self.assertEqual(initial.data["cash_balance"], 600)

        adjusted = self.client.post("/api/financial-position/", {
            "as_of_date": "2026-11-30", "cash_balance": 300,
            "adjustment_reason": "asset_purchase",
            "adjustment_note": "Nimenunua generator",
        }, format="json")
        self.assertEqual(adjusted.status_code, 201, adjusted.data)
        self.assertEqual(adjusted.data["adjustment_amount"], 300)
        self.assertIsNotNone(adjusted.data["matched_asset"])

        later = self.client.get("/api/financial-position/summary/?as_of=2026-12-28")
        self.assertEqual(later.status_code, 200, later.data)
        self.assertEqual(later.data["cash_balance"], 800)
        self.assertEqual(later.data["accumulated_profit"], 1500)

    def test_vehicle_market_value_and_owner_debt_feed_asset_kpis(self):
        AssetRecord.objects.create(
            owner=self.owner, name="Bajaj", category="vehicle", vehicle=self.vehicle,
            acquisition_date=date(2025, 1, 1), acquisition_cost=6000000,
            residual_value=600000, useful_life_months=60, depreciation_method="straight_line",
        )
        self.vehicle.market_value = 6000000
        self.vehicle.save(update_fields=["market_value"])
        PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="fundi", amount=300000,
            date_incurred=date(2026, 1, 1), due_date=date(2027, 1, 1),
        )
        Return.objects.create(vehicle=self.vehicle, day=date(2026, 11, 2), amount=16000)
        response = self.client.get("/api/kpis/summary/?from=2026-11&to=2026-11")
        self.assertEqual(response.status_code, 200, response.data)
        metrics = {item["code"]: item for item in response.data["metrics"]}
        self.assertNotIn("current_ratio", metrics)
        self.assertNotIn("working_capital", metrics)
        self.assertEqual(metrics["debt_to_asset_ratio"]["data_status"], "available")
        self.assertAlmostEqual(metrics["debt_to_asset_ratio"]["value"], 5.0, places=2)
        period_profit = build_report(self.owner, "2026-11", "2026-11")["totals"]["profit"]
        accumulated_profit = build_report(self.owner, "2026-01", "2026-11")["totals"]["profit"]
        expected_roi = period_profit / (6000000 + accumulated_profit) * 100
        self.assertAlmostEqual(metrics["return_on_investment"]["value"], expected_roi, places=2)
        self.assertNotIn("return_on_assets", metrics)
