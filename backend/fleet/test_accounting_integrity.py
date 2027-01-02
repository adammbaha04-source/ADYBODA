from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from fleet.models import BudgetPlan, InsuranceRecord, PaymentRecord, PersonalExpense, ServiceRecord, TyreRecord, Vehicle
from fleet.personal_debts import DebtPayment, PersonalDebt
from fleet.gov_debts import create_tra_plan
from fleet.reports import build_budget_actuals, vehicle_month, _owner_debt_expenses
from fleet.ai_tools import get_financial_summary, get_payments_summary, get_services

User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class AccountingIntegrityTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("phase2_owner", password="secret123")
        self.vehicle = Vehicle.objects.create(
            owner=self.owner, name="P2A", daily_target=16000, working_days_count=6
        )
        self.client.force_authenticate(self.owner)

    def test_unpaid_service_creates_linked_debt_atomically(self):
        response = self.client.post(
            "/api/service-records/",
            {
                "vehicle": self.vehicle.id,
                "day": "2026-12-01",
                "tool": "Oil",
                "count": 2,
                "unit_price": 5000,
                "seller": "Fundi Juma",
                "is_paid": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        service = ServiceRecord.objects.get(pk=response.data["id"])
        debt = PersonalDebt.objects.get(source_service=service)
        self.assertFalse(service.is_paid)
        self.assertEqual(debt.amount, 10000)
        self.assertEqual(debt.category, "service")
        self.assertEqual(debt.vehicle, self.vehicle)

    def test_service_payment_status_cannot_be_changed_after_creation(self):
        service = ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 1), tool="Oil",
            count=1, unit_price=5000, is_paid=True,
        )
        response = self.client.patch(
            f"/api/service-records/{service.id}/",
            {"is_paid": False},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        service.refresh_from_db()
        self.assertTrue(service.is_paid)
        self.assertFalse(PersonalDebt.objects.filter(source_service=service).exists())

    def test_service_with_linked_debt_cannot_be_marked_paid_manually(self):
        service = ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 1), tool="Oil",
            count=1, unit_price=5000, is_paid=False,
        )
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, vehicle_plate=self.vehicle.name,
            creditor="Fundi", category="service", amount=5000,
            date_incurred=service.day, source_service=service,
        )
        response = self.client.patch(
            f"/api/service-records/{service.id}/",
            {"is_paid": True},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        service.refresh_from_db()
        debt.refresh_from_db()
        self.assertFalse(service.is_paid)
        self.assertEqual(debt.balance, 5000)

    def test_service_debt_updates_with_service_and_preserves_paid_balance(self):
        service = ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 1), tool="Brake",
            count=2, unit_price=5000, is_paid=False,
        )
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, vehicle_plate=self.vehicle.name,
            creditor="Fundi", category="service", amount=10000,
            date_incurred=service.day, source_service=service,
        )
        DebtPayment.objects.create(
            debt=debt, amount=4000, paid_on=date(2026, 12, 2), source="owner_pocket"
        )
        response = self.client.patch(
            f"/api/service-records/{service.id}/",
            {"unit_price": 7000},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        debt.refresh_from_db()
        self.assertEqual(debt.amount, 14000)
        self.assertEqual(debt.balance, 10000)
        response = self.client.patch(
            f"/api/service-records/{service.id}/",
            {"unit_price": 1000},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        debt.refresh_from_db()
        self.assertEqual(debt.amount, 14000)

    def test_service_with_payment_history_cannot_be_deleted(self):
        service = ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 1), tool="Oil",
            count=1, unit_price=10000, is_paid=False,
        )
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="Fundi",
            category="service", amount=10000, date_incurred=service.day,
            source_service=service,
        )
        DebtPayment.objects.create(
            debt=debt, amount=1000, paid_on=date(2026, 12, 2), source="collection"
        )
        response = self.client.delete(f"/api/service-records/{service.id}/")
        self.assertEqual(response.status_code, 400)
        self.assertTrue(ServiceRecord.objects.filter(pk=service.id).exists())
        self.assertTrue(PersonalDebt.objects.filter(pk=debt.id).exists())

    def test_debt_payment_records_its_funding_source(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="fundi",
            amount=20000, date_incurred=date(2026, 12, 1),
        )
        response = self.client.post(
            f"/api/personal-debts/{debt.id}/pay/",
            {"amount": 5000, "paid_on": "2026-12-03", "source": "owner_pocket"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        payment = debt.payments.get()
        self.assertEqual(payment.source, "owner_pocket")
        self.assertEqual(response.data["payments"][0]["source"], "owner_pocket")

    def test_owner_service_debts_remain_partially_payable(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="service",
            amount=20000, date_incurred=date(2026, 12, 1), allow_partial=False,
        )
        response = self.client.post(
            f"/api/personal-debts/{debt.id}/pay/",
            {"amount": 5000, "paid_on": "2026-12-03", "source": "collection"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        debt.refresh_from_db()
        self.assertEqual(debt.balance, 15000)

    def test_government_debt_rejects_partial_payment_when_not_allowed(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="TRA", category="serikali",
            gov_type="tra", amount=20000, date_incurred=date(2026, 12, 1),
            allow_partial=False,
        )
        response = self.client.post(
            f"/api/personal-debts/{debt.id}/pay/",
            {"amount": 5000, "paid_on": "2026-12-03"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(debt.payments.count(), 0)
        response = self.client.post(
            f"/api/personal-debts/{debt.id}/pay/",
            {"amount": 20000, "paid_on": "2026-12-03"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_paid_debt_cannot_be_deleted_or_reduced_below_paid_amount(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="fundi",
            amount=20000, date_incurred=date(2026, 12, 1),
        )
        self.client.post(
            f"/api/personal-debts/{debt.id}/pay/",
            {"amount": 5000, "paid_on": "2026-12-03", "source": "collection"},
            format="json",
        )
        response = self.client.patch(
            f"/api/personal-debts/{debt.id}/",
            {"amount": 4000},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.delete(f"/api/personal-debts/{debt.id}/")
        self.assertEqual(response.status_code, 400)
        self.assertTrue(PersonalDebt.objects.filter(pk=debt.id).exists())
        self.assertEqual(debt.payments.count(), 1)

    def test_shared_budget_actuals_use_paid_records_and_exclude_driver_debt_repayments(self):
        ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 1), tool="Oil",
            count=1, unit_price=5000, is_paid=True,
        )
        unpaid_service = ServiceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 2), tool="Brake",
            count=1, unit_price=8000, is_paid=False,
        )
        service_debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, category="service",
            creditor="Fundi", amount=8000, date_incurred=unpaid_service.day,
            source_service=unpaid_service,
        )
        DebtPayment.objects.create(
            debt=service_debt, amount=2500, paid_on=date(2026, 12, 4), source="collection"
        )
        TyreRecord.objects.create(vehicle=self.vehicle, day=date(2026, 12, 3), amount=1500)
        InsuranceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 3),
            insurance_type="Third party", amount=3000, months=12,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 3), payment_type="TRA",
            amount=4000, is_paid=True,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 3), payment_type="debt_payment",
            amount=9000, is_paid=True,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 4), payment_type="TRA",
            amount=5000, is_paid=False,
        )
        fundi_debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, category="fundi",
            creditor="Fundi mwingine", amount=10000, date_incurred=date(2026, 12, 1),
        )
        DebtPayment.objects.create(
            debt=fundi_debt, amount=2000, paid_on=date(2026, 12, 5), source="owner_pocket"
        )
        PersonalExpense.objects.create(
            owner=self.owner, day=date(2026, 12, 5), category="binafsi", amount=3000,
        )
        unassigned_debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="Mtoa huduma", category="fundi",
            amount=4000, date_incurred=date(2026, 12, 1),
        )
        DebtPayment.objects.create(
            debt=unassigned_debt, amount=1000, paid_on=date(2026, 12, 6), source="owner_pocket",
        )

        actuals = build_budget_actuals(self.owner, "2026-12", "2026-12")
        self.assertEqual(actuals["business"]["service"], 7500)
        self.assertEqual(actuals["business"]["tairi"], 1500)
        self.assertEqual(actuals["business"]["bima"], 3000)
        self.assertEqual(actuals["business"]["gov_tra"], 4000)
        self.assertEqual(actuals["business"]["deni"], 3000)
        self.assertEqual(actuals["personal"]["binafsi"], 3000)
        self.assertEqual(actuals["sources"]["service"]["collection"], 2500)
        self.assertEqual(actuals["sources"]["deni"]["owner_pocket"], 3000)
        vehicle_actuals = build_budget_actuals(self.owner, "2026-12", "2026-12", self.vehicle.id)
        self.assertEqual(vehicle_actuals["business"]["deni"], 2000)
        self.assertEqual(vehicle_actuals["personal"]["binafsi"], 0)
        expense_summary = self.client.get("/api/expense-summary/", {"month": "2026-12"})
        self.assertEqual(expense_summary.status_code, 200)
        self.assertEqual(expense_summary.data["vehicle"]["malipo"], 19000)
        service_summary = get_services(
            self.owner, {"date_from": "2026-12-01", "date_to": "2026-12-31"}
        )
        self.assertEqual(service_summary["total_service_tzs"], 13000)
        self.assertEqual(service_summary["total_paid_tzs"], 7500)
        self.assertEqual(service_summary["total_unpaid_tzs"], 5500)

    def test_report_profit_does_not_count_payment_of_existing_government_debt_twice(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="TRA",
            category="serikali", gov_type="tra", amount=10000,
            date_incurred=date(2026, 12, 1), allow_partial=True,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 4), payment_type="TRA",
            amount=10000, is_paid=True,
        )
        debt.refresh_from_db()
        self.assertEqual(debt.balance, 0)
        report = self.client.get("/api/reports/", {"from": "2026-12", "to": "2026-12"})
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.data["totals"]["other_payments"], 0)
        self.assertEqual(report.data["totals"]["other_debt_expenses"], 10000)
        self.assertEqual(report.data["totals"]["expenses"], 10000)
        self.assertEqual(report.data["budget_actuals"]["business"]["gov_tra"], 10000)

    def test_daily_parking_debt_is_recognized_only_for_days_in_selected_period(self):
        today = date.today()
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="Maegesho",
            category="serikali", gov_type="maegesho", amount=0,
            date_incurred=today - timedelta(days=2),
            accrue_from=today - __import__("datetime").timedelta(days=2),
            daily_rate=1000,
        )
        report = self.client.get(
            "/api/reports/",
            {"from": today.strftime("%Y-%m"), "to": today.strftime("%Y-%m")},
        )
        self.assertEqual(report.status_code, 200)
        month_start = today.replace(day=1)
        accrual_end = today
        expected_days = max(0, (accrual_end - month_start).days + 1)
        self.assertEqual(
            report.data["totals"]["other_debt_expenses"],
            expected_days * 1000,
        )

    def test_fundi_debt_is_expense_when_incurred_not_when_repaid(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="Fundi",
            category="fundi", amount=7000, date_incurred=date(2026, 12, 1),
        )
        DebtPayment.objects.create(
            debt=debt, amount=2000, paid_on=date(2026, 12, 5), source="collection",
        )
        self.assertEqual(PersonalDebt.objects.filter(owner=self.owner, vehicle=self.vehicle).count(), 1)
        self.assertEqual(len(_owner_debt_expenses(self.vehicle, "2026-12")), 1)
        report = self.client.get("/api/reports/", {"from": "2026-12", "to": "2026-12"})
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.data["totals"]["other_debt_expenses"], 7000)
        self.assertEqual(report.data["budget_actuals"]["business"]["deni"], 2000)

    def test_adyai_payment_summary_separates_expenses_settlements_and_driver_repayments(self):
        debt = PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="TRA",
            category="serikali", gov_type="tra", amount=10000,
            date_incurred=date(2026, 12, 1), allow_partial=True,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 4), payment_type="TRA",
            amount=10000, is_paid=True,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 5), payment_type="TRA",
            amount=5000, is_paid=False,
        )
        PaymentRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 12, 6), payment_type="debt_payment",
            amount=9000, is_paid=True,
        )
        summary = get_payments_summary(
            self.owner, {"date_from": "2026-12-01", "date_to": "2026-12-31"}
        )
        self.assertEqual(summary["total_paid_tzs"], 10000)
        self.assertEqual(summary["total_debt_settlements_tzs"], 10000)
        self.assertEqual(summary["total_new_expenses_paid_tzs"], 0)
        self.assertEqual(summary["total_driver_debt_repayments_tzs"], 9000)
        self.assertEqual(summary["total_unpaid_liabilities_tzs"], 5000)

    def test_adyai_financial_summary_uses_report_and_budget_actuals(self):
        PersonalDebt.objects.create(
            owner=self.owner, vehicle=self.vehicle, creditor="Fundi",
            category="fundi", amount=12000, date_incurred=date(2026, 12, 1),
        )
        summary = get_financial_summary(
            self.owner, {"from_month": "2026-12", "to_month": "2026-12"}
        )
        self.assertTrue(summary["budget_comparison_available"])
        self.assertIn("budget_actuals", summary)
        self.assertEqual(summary["owner_liabilities_outstanding_tzs"], 12000)
        vehicle_summary = get_financial_summary(
            self.owner,
            {"from_month": "2026-12", "to_month": "2026-12", "vehicle_id": self.vehicle.id},
        )
        self.assertFalse(vehicle_summary["budget_comparison_available"])
        self.assertEqual(vehicle_summary["budget"], {"business": {}, "personal": {}})
        self.assertEqual(vehicle_summary["owner_liabilities_outstanding_tzs"], 12000)

    def test_annual_financial_summary_sums_all_monthly_budgets(self):
        for month in range(1, 13):
            BudgetPlan.objects.create(
                owner=self.owner, month=f"2026-{month:02d}",
                scope="business", category="service", amount=10000,
            )
        summary = get_financial_summary(
            self.owner, {"from_month": "2026-01", "to_month": "2026-12"}
        )
        self.assertEqual(summary["budget"]["business"]["service"], 120000)
        self.assertEqual(len(summary["monthly"]), 12)

    def test_unpaid_government_payment_does_not_reduce_tra_debt(self):
        create_tra_plan(self.vehicle, 2026, 40000)
        debt = PersonalDebt.objects.filter(vehicle=self.vehicle, gov_type="tra").order_by("active_from").first()
        response = self.client.post(
            "/api/payment-records/",
            {
                "vehicle": self.vehicle.id,
                "day": "2026-01-15",
                "payment_type": "TRA",
                "amount": 10000,
                "is_paid": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        debt.refresh_from_db()
        self.assertEqual(debt.paid_total, 0)

    def test_insurance_edit_reconciles_generated_future_debt(self):
        insurance = InsuranceRecord.objects.create(
            vehicle=self.vehicle, day=date(2026, 1, 1),
            insurance_type="Comprehensive", amount=10000, months=12,
        )
        debt = PersonalDebt.objects.get(source_insurance=insurance)
        self.assertEqual(debt.amount, 10000)
        insurance.amount = 15000
        insurance.save(update_fields=["amount"])
        debt.refresh_from_db()
        self.assertEqual(debt.amount, 15000)
