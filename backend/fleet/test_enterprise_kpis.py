from datetime import date
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import DriverPeriod, DriverReliabilityEvent, KPISetting, Membership, Return, Vehicle
from fleet.personal_debts import PersonalDebt

User = get_user_model()


class EnterpriseKPIDataFoundationTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("enterprise_owner", password="test-password")
        self.other_owner = User.objects.create_user("enterprise_other", password="test-password")
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="E-01", daily_target=16000, working_days_count=6
        )
        self.foreign_vehicle = Vehicle.objects.create(
            owner=self.other_owner, name="FOREIGN-01", daily_target=16000, working_days_count=6
        )
        self.manager = User.objects.create_user("enterprise_manager", password="test-password")
        self.manager_membership = Membership.objects.create(
            user=self.manager, business_owner=self.owner, role="manager"
        )
        self.manager_membership.vehicles.set([self.vehicle])
        self.driver = User.objects.create_user("enterprise_driver", password="test-password")
        self.driver_membership = Membership.objects.create(
            user=self.driver, business_owner=self.owner, role="driver"
        )
        self.driver_membership.vehicles.set([self.vehicle])
        self.client.force_authenticate(self.owner)

    def test_driver_periods_close_previous_and_returns_keep_historical_driver(self):
        first = self.client.post(
            "/api/driver-periods/",
            {"vehicle": self.vehicle.id, "driver_name": "Juma", "from_date": "2026-01-01"},
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        second = self.client.post(
            "/api/driver-periods/",
            {"vehicle": self.vehicle.id, "driver_name": "Asha", "from_date": "2026-02-01"},
            format="json",
        )
        self.assertEqual(second.status_code, 201)
        first_period = DriverPeriod.objects.get(pk=first.data["id"])
        self.assertEqual(first_period.to_date, date(2026, 1, 31))

        old_return = self.client.post(
            "/api/returns/",
            {"vehicle": self.vehicle.id, "day": "2026-01-15", "amount": 16000},
            format="json",
        )
        new_return = self.client.post(
            "/api/returns/",
            {"vehicle": self.vehicle.id, "day": "2026-02-05", "amount": 16000},
            format="json",
        )
        self.assertEqual(old_return.status_code, 201)
        self.assertEqual(new_return.status_code, 201)
        self.assertEqual(Return.objects.get(pk=old_return.data["id"]).driver_period_id, first.data["id"])
        self.assertEqual(Return.objects.get(pk=old_return.data["id"]).driver_name_snapshot, "Juma")
        self.assertEqual(Return.objects.get(pk=new_return.data["id"]).driver_period_id, second.data["id"])
        self.assertEqual(Return.objects.get(pk=new_return.data["id"]).driver_name_snapshot, "Asha")

    def test_downtime_is_scoped_and_overlapping_periods_are_rejected(self):
        payload = {
            "vehicle": self.vehicle.id,
            "started_at": "2026-03-01T08:00:00Z",
            "ended_at": "2026-03-01T12:00:00Z",
            "category": "breakdown",
            "notes": "Engine issue",
        }
        created = self.client.post("/api/downtime/", payload, format="json")
        self.assertEqual(created.status_code, 201)

        overlap = dict(payload, started_at="2026-03-01T11:00:00Z", ended_at="2026-03-01T14:00:00Z")
        rejected = self.client.post("/api/downtime/", overlap, format="json")
        self.assertEqual(rejected.status_code, 400)

        self.client.force_authenticate(self.driver)
        self.assertEqual(self.client.get("/api/downtime/").status_code, 403)
        self.client.force_authenticate(self.other_owner)
        self.assertEqual(self.client.get("/api/downtime/").data, [])

    def test_manager_can_record_downtime_for_assigned_vehicle_only(self):
        self.client.force_authenticate(self.manager)
        payload = {
            "vehicle": self.vehicle.id,
            "started_at": "2026-03-02T08:00:00Z",
            "ended_at": None,
            "category": "maintenance",
            "notes": "Workshop",
        }
        self.assertEqual(self.client.post("/api/downtime/", payload, format="json").status_code, 201)
        payload["vehicle"] = self.foreign_vehicle.id
        self.assertEqual(self.client.post("/api/downtime/", payload, format="json").status_code, 404)

    def test_driver_reliability_event_requires_owner_confirmation(self):
        period = DriverPeriod.objects.create(
            vehicle=self.vehicle, driver_name="Juma", from_date=date(2026, 1, 1)
        )
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            "/api/driver-reliability-events/",
            {
                "driver_period": period.id,
                "event_date": "2026-03-03",
                "event_type": "late_handover",
                "severity": "medium",
                "evidence": "Handover record signed late.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        event_id = response.data["id"]
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(self.client.post(f"/api/driver-reliability-events/{event_id}/confirm/").status_code, 403)

        self.client.force_authenticate(self.owner)
        confirmed = self.client.post(f"/api/driver-reliability-events/{event_id}/confirm/")
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.data["status"], "confirmed")

    def test_kpi_target_changes_preserve_previous_effective_period(self):
        first = self.client.post(
            "/api/kpi-settings/",
            {"kpi_code": "collection_rate", "target_value": "95.00", "effective_from": "2026-01-01"},
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        second = self.client.post(
            "/api/kpi-settings/",
            {"kpi_code": "collection_rate", "target_value": "97.00", "effective_from": "2026-02-01"},
            format="json",
        )
        self.assertEqual(second.status_code, 201)
        previous = KPISetting.objects.get(pk=first.data["id"])
        self.assertEqual(previous.effective_to, date(2026, 1, 31))


class EnterpriseKPISummaryTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("kpi_owner", password="test-password")
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="KPI-01", daily_target=16000, working_days_count=6
        )
        self.client.force_authenticate(self.owner)

    def test_summary_returns_approved_catalog_and_marks_unavailable_data(self):
        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total"], 20)
        self.assertEqual(len(response.data["metrics"]), 20)
        metrics = {row["code"]: row for row in response.data["metrics"]}
        self.assertEqual(metrics["operating_cash_flow"]["data_status"], "not_started")
        self.assertEqual(metrics["debt_to_asset_ratio"]["data_status"], "not_started")
        self.assertIn("profit_to_debt_coverage", metrics)
        self.assertNotIn("current_ratio", metrics)
        self.assertNotIn("working_capital", metrics)
        self.assertNotIn("driver_turnover_rate", metrics)
        self.assertNotIn("return_on_capital_employed", metrics)
        self.assertNotIn("asset_growth_rate", metrics)
        self.assertNotIn("return_on_assets", metrics)
        self.assertIn("return_on_investment", metrics)
        self.assertNotIn("revenue_growth", metrics)
        self.assertNotIn("operating_surplus_margin", metrics)
        self.assertNotIn("operating_expense_ratio", metrics)
        # The existing debt engine treats an unrecorded expected return as a shortfall;
        # with a valid positive target, zero recorded collections is therefore a real 0% result.
        self.assertEqual(metrics["collection_rate"]["data_status"], "available")
        self.assertEqual(metrics["collection_rate"]["value"], 0.0)
        self.assertEqual(metrics["vehicle_utilization"]["data_status"], "insufficient")
        self.assertEqual(metrics["maintenance_cost_per_vehicle"]["data_status"], "available")
        self.assertEqual(metrics["maintenance_cost_per_vehicle"]["value"], 0.0)
        self.assertEqual(metrics["debt_collection_efficiency"]["data_status"], "not_applicable")
        self.assertEqual(metrics["outstanding_debt_ratio"]["data_status"], "not_applicable")
        self.assertEqual(metrics["debt_aging"]["data_status"], "not_applicable")
        self.assertEqual(metrics["profit_to_debt_coverage"]["data_status"], "not_applicable")
        self.assertEqual(metrics["preventive_maintenance_compliance"]["data_status"], "not_applicable")

    def test_debt_to_asset_uses_vehicle_market_values_only(self):
        self.vehicle.market_value = 1_000_000
        self.vehicle.save(update_fields=["market_value"])
        PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", amount=200_000,
            date_incurred=date(2026, 2, 1), due_date=None,
        )

        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        metric = next(row for row in response.data["metrics"] if row["code"] == "debt_to_asset_ratio")

        self.assertEqual(metric["data_status"], "available")
        self.assertEqual(metric["value"], 20.0)
        self.assertIn("thamani ya sokoni ya magari", metric["formula"])

    def test_roi_uses_vehicle_value_plus_accumulated_profit_in_investment_base(self):
        self.vehicle.market_value = 100_000
        self.vehicle.save(update_fields=["market_value"])
        created = self.client.post(
            "/api/returns/",
            {"vehicle": self.vehicle.id, "day": "2026-02-02", "amount": 20_000},
            format="json",
        )
        self.assertEqual(created.status_code, 201)

        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        metrics = {row["code"]: row for row in response.data["metrics"]}
        roi = metrics["return_on_investment"]

        self.assertEqual(roi["data_status"], "available")
        self.assertIn("thamani ya sokoni ya magari + faida yote iliyokusanywa", roi["formula"])
        self.assertNotIn("return_on_assets", metrics)

    def test_profit_to_debt_coverage_includes_debts_without_due_date(self):
        PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", amount=100000,
            date_incurred=date(2026, 2, 1), due_date=None,
        )
        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        metric = next(row for row in response.data["metrics"] if row["code"] == "profit_to_debt_coverage")
        self.assertEqual(metric["data_status"], "available")
        self.assertEqual(metric["value"], -100.0)

    def test_driver_reliability_uses_only_confirmed_driver_events(self):
        period = DriverPeriod.objects.create(
            vehicle=self.vehicle, driver_name="Juma",
            from_date=date(2026, 2, 1), to_date=date(2026, 2, 28),
        )
        DriverReliabilityEvent.objects.create(
            driver_period=period, event_date=date(2026, 2, 2),
            event_type="late_handover", severity="high",
            evidence="Handover was confirmed late.", status="confirmed",
        )
        DriverReliabilityEvent.objects.create(
            driver_period=period, event_date=date(2026, 2, 3),
            event_type="missed_collection", severity="medium",
            evidence="Pending report, not confirmed.", status="pending",
        )
        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        metric = next(row for row in response.data["metrics"] if row["code"] == "driver_reliability")
        self.assertEqual(metric["data_status"], "available")
        self.assertLess(metric["value"], 100.0)

    def test_vehicle_utilization_does_not_treat_unrecorded_days_as_non_working(self):
        Return.objects.create(vehicle=self.vehicle, day=date(2026, 2, 2), amount=16000)
        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        metric = next(row for row in response.data["metrics"] if row["code"] == "vehicle_utilization")
        self.assertEqual(metric["data_status"], "available")
        self.assertEqual(metric["value"], 100.0)

    def test_collection_rate_uses_existing_return_and_effective_target(self):
        Return.objects.create(
            vehicle=self.vehicle, day=date(2026, 2, 2), amount=16000
        )
        KPISetting.objects.create(
            owner=self.owner, kpi_code="collection_rate", target_value="90.00",
            effective_from=date(2026, 2, 1)
        )
        response = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        self.assertEqual(response.status_code, 200)
        metric = next(row for row in response.data["metrics"] if row["code"] == "collection_rate")
        self.assertEqual(metric["data_status"], "available")
        self.assertEqual(metric["target"], 90.0)
        self.assertIsNotNone(metric["value"])

    def test_kpi_summary_rejects_non_owner_and_foreign_vehicle(self):
        manager = User.objects.create_user("kpi_manager", password="test-password")
        Membership.objects.create(user=manager, business_owner=self.owner, role="manager")
        self.client.force_authenticate(manager)
        forbidden = self.client.get("/api/kpis/summary/?from=2026-02&to=2026-02")
        self.assertEqual(forbidden.status_code, 403)

        other = User.objects.create_user("kpi_foreign", password="test-password")
        foreign_vehicle = Vehicle.objects.create(
            owner=other, name="FOREIGN-KPI", daily_target=16000, working_days_count=6
        )
        self.client.force_authenticate(self.owner)
        hidden = self.client.get(
            f"/api/kpis/summary/?from=2026-02&to=2026-02&vehicle={foreign_vehicle.id}"
        )
        self.assertEqual(hidden.status_code, 404)
