from datetime import date
from django.test import override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from fleet.models import Vehicle, DriverPeriod, Return, LostDays, ServiceRecord, PaymentRecord, PersonalExpense, BudgetPlan
from fleet.pdf_charts import chart_flowables
from fleet.pdf_report import AVAIL, S, _enterprise_kpi_table, _budget_comparison_table
from reportlab.platypus import KeepTogether, Paragraph

User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class ReportTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("rep_owner", password="x")
        self.other = User.objects.create_user("rep_other", password="x")
        self.v = Vehicle.objects.create(owner=self.owner, name="R1", daily_target=16000, working_days_count=6)
        DriverPeriod.objects.create(vehicle=self.v, driver_name="Juma", from_date=date(1900, 1, 1))
        Return.objects.create(vehicle=self.v, day=date(2026, 1, 5), amount=96000)
        LostDays.objects.create(vehicle=self.v, month="2026-01", week_number=1, days=1)
        ServiceRecord.objects.create(vehicle=self.v, day=date(2026, 1, 9), tool="Oil", count=1, unit_price=5000)
        PaymentRecord.objects.create(vehicle=self.v, day=date(2026, 1, 10), payment_type="TRA", amount=2000)
        PaymentRecord.objects.create(vehicle=self.v, day=date(2026, 1, 11), payment_type="debt_payment", amount=3000)
        PersonalExpense.objects.create(owner=self.owner, day=date(2026, 1, 12), category="chakula", amount=4000)
        self.client.force_authenticate(self.owner)

    def test_report_totals_follow_the_rules(self):
        r = self.client.get("/api/reports/", {"from": "2026-01", "to": "2026-01"})
        self.assertEqual(r.status_code, 200)
        t = r.data["totals"]
        self.assertEqual(t["collected"], 96000)
        self.assertEqual(t["lost_days"], 1)
        self.assertEqual(t["lost_amount"], 16000)
        self.assertEqual(t["expenses"], 5000 + 2000)          # service + TRA; debt payment is not an expense
        # A debt payment only reduces debt that exists. Here there was no debt, so 0 is applied (existing rule).
        self.assertEqual(t["debt_payments"], 0)
        self.assertEqual(t["personal"], 4000)
        self.assertEqual(t["profit"], 96000 - 7000 - 4000 - 16000)
        self.assertEqual(t["achieved_pct"], round(t["collected"] * 100 / t["target"], 1))
        self.assertTrue(r.data["budget_comparison_available"])
        self.assertEqual(r.data["vehicles"][0]["profit"], 96000 - 7000 - 16000)
        self.assertEqual(r.data["vehicles"][0]["driver"], "Juma")

    def test_vehicle_filtered_report_does_not_charge_owner_personal_expenses_to_vehicle(self):
        BudgetPlan.objects.create(owner=self.owner, month="2026-01", scope="business", category="service", amount=20000)
        r = self.client.get("/api/reports/", {"from": "2026-01", "to": "2026-01", "vehicle": self.v.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["totals"]["personal"], 0)
        self.assertEqual(r.data["totals"]["profit"], 96000 - 7000 - 16000)
        self.assertFalse(r.data["budget_comparison_available"])
        self.assertEqual(r.data["budget_plans"][0]["amount"], 20000)
        self.assertEqual(r.data["budget_actuals"]["personal"]["chakula"], 0)

    def test_pdf_report_handles_special_characters_in_vehicle_identity(self):
        self.v.name = "Bajaji & <Mteja>"
        self.v.vehicle_type = "Boda <Premium> & salama"
        self.v.save(update_fields=["name", "vehicle_type"])
        response = self.client.get("/api/reports/pdf/", {"from": "2026-01", "to": "2026-01"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_pdf_report_rejects_malformed_vehicle_ids(self):
        payloads = [
            "1 OR 1=1",
            "1' OR '1'='1",
            "1;SELECT 1",
            "abc",
            "-1",
            "0",
        ]
        for payload in payloads:
            with self.subTest(vehicle=payload):
                response = self.client.get(
                    "/api/reports/pdf/",
                    {"from": "2026-01", "to": "2026-01", "vehicle": payload},
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["detail"], "Invalid vehicle ID.")

    def test_single_month_pdf_includes_all_graphs_from_graphs_tab(self):
        report = self.client.get("/api/reports/", {"from": "2026-01", "to": "2026-01"}).data
        exp_rows = [("Service", report["totals"]["service"])]
        flowables = chart_flowables(report, S, AVAIL, exp_rows)
        titles = [
            item._content[0].getPlainText()
            for item in flowables
            if isinstance(item, KeepTogether)
            and item._content
            and isinstance(item._content[0], Paragraph)
        ]
        expected = [
            "Uchambuzi wa Kipindi",
            "Mwenendo wa Mapato dhidi ya Target",
            "Mapato ya Wiki kwa Kila Gari",
            "Mgawanyo wa Matumizi kwa Kategoria",
            "Target dhidi ya Mapato kwa Mwezi",
            "Deni Jipya dhidi ya Malipo ya Deni",
            "Mwenendo wa Faida Halisi",
            "Target dhidi ya Mapato kwa Kila Gari",
        ]
        for title in expected:
            self.assertIn(title, titles)

    def test_pdf_enterprise_kpi_table_includes_available_and_unavailable_metrics(self):
        table = _enterprise_kpi_table({
            "metrics": [
                {
                    "code": "collection_rate", "title": "Collection Rate", "value": 95.5,
                    "previous_value": 88.0, "target": 90.0, "unit": "percent",
                    "status": "good", "status_label": "Lengo limefikiwa",
                    "meaning": "Makusanyo dhidi ya target.", "impact": "Ufanisi umeongezeka.",
                    "action": "Endelea kufuatilia.",
                },
                {
                    "code": "budget_variance", "title": "Budget Variance", "value": None,
                    "previous_value": None, "target": None, "unit": "percent",
                    "status": "insufficient", "status_label": "Taarifa hazitoshi",
                    "meaning": "Weka bajeti kwanza.", "impact": "", "action": "Rekodi bajeti.",
                },
            ]
        }, AVAIL)
        self.assertIsNotNone(table)
        self.assertEqual(len(table._cellvalues), 3)
        self.assertEqual(len(table._cellvalues[1]), 6)


    def test_pdf_budget_comparison_uses_report_budget_plans_and_paid_actuals(self):
        table = _budget_comparison_table({
            "budget_comparison_available": True,
            "budget_plans": [
                {"scope": "business", "category": "service", "amount": 20000},
                {"scope": "personal", "category": "chakula", "amount": 10000},
            ],
            "budget_actuals": {
                "business": {"service": 5000},
                "personal": {"chakula": 12000},
            },
        }, AVAIL)
        self.assertIsNotNone(table)
        self.assertEqual(len(table._cellvalues), 4)  # header, two categories, total
        service_row = table._cellvalues[1]
        personal_row = table._cellvalues[2]
        self.assertEqual(service_row[0].getPlainText(), "Service na vipuri")
        self.assertEqual(service_row[1].getPlainText(), "TSh 20,000")
        self.assertEqual(service_row[2].getPlainText(), "TSh 5,000")
        self.assertEqual(service_row[4].getPlainText(), "25.0%")
        self.assertEqual(personal_row[0].getPlainText(), "Binafsi · Chakula")
        self.assertEqual(personal_row[3].getPlainText(), "(TSh 2,000)")

    def test_pdf_budget_comparison_is_not_shown_for_single_vehicle(self):
        self.assertIsNone(_budget_comparison_table({
            "budget_comparison_available": False,
            "budget_plans": [{"scope": "business", "category": "service", "amount": 20000}],
            "budget_actuals": {"business": {"service": 5000}},
        }, AVAIL))

    def test_target_is_not_counted_as_collected(self):
        r = self.client.get("/api/reports/", {"from": "2026-01", "to": "2026-01"})
        self.assertNotEqual(r.data["totals"]["target"], r.data["totals"]["collected"])

    def test_bad_range_and_other_owner(self):
        r = self.client.get("/api/reports/", {"from": "2026-03", "to": "2026-01"})
        self.assertEqual(r.status_code, 400)
        self.client.force_authenticate(self.other)
        r = self.client.get("/api/reports/", {"from": "2026-01", "to": "2026-01"})
        self.assertEqual(r.data["totals"]["collected"], 0)
        self.assertEqual(r.data["vehicles"], [])
