from datetime import date

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.models import Membership, PersonalExpense, FinancialPositionSnapshot
from fleet.personal_debts import PersonalDebt

User = get_user_model()


class OwnerFinancialDataBoundaryTests(APITestCase):
    """Owner-only finance endpoints must not expose data to staff or another owner."""

    def setUp(self):
        self.owner = User.objects.create_user("finance_boundary_owner", password="Strong-Test-Pass-2026!")
        self.other_owner = User.objects.create_user("finance_boundary_other", password="Strong-Test-Pass-2026!")
        self.manager = User.objects.create_user("finance_boundary_manager", password="Strong-Test-Pass-2026!")
        self.driver = User.objects.create_user("finance_boundary_driver", password="Strong-Test-Pass-2026!")

        Membership.objects.create(user=self.manager, business_owner=self.owner, role="manager")
        Membership.objects.create(user=self.driver, business_owner=self.owner, role="driver")

        self.expense = PersonalExpense.objects.create(
            owner=self.owner, day=date(2026, 12, 10), category="chakula", amount=25000
        )
        self.debt = PersonalDebt.objects.create(
            owner=self.owner, creditor="Fundi", category="fundi",
            description="Matengenezo", amount=100000, date_incurred=date(2026, 12, 1),
        )
        self.snapshot = FinancialPositionSnapshot.objects.create(
            owner=self.owner, as_of_date=date(2026, 12, 30), cash_balance=750000
        )

    def test_other_owner_cannot_read_personal_expense_or_snapshot_by_id(self):
        self.client.force_authenticate(self.other_owner)
        self.assertEqual(self.client.get("/api/personal-expenses/").data, [])
        self.assertEqual(self.client.get(f"/api/personal-expenses/{self.expense.id}/").status_code, 404)
        self.assertEqual(self.client.get("/api/financial-position/").data, [])
        self.assertEqual(self.client.get(f"/api/financial-position/{self.snapshot.id}/").status_code, 404)

    def test_other_owner_cannot_read_or_pay_another_owners_debt(self):
        self.client.force_authenticate(self.other_owner)
        self.assertEqual(self.client.get("/api/personal-debts/").data, [])
        self.assertEqual(self.client.get(f"/api/personal-debts/{self.debt.id}/").status_code, 404)
        response = self.client.post(
            f"/api/personal-debts/{self.debt.id}/pay/",
            {"amount": 1000, "paid_on": "2026-12-31"}, format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.debt.refresh_from_db()
        self.assertEqual(self.debt.payments.count(), 0)

    def test_manager_and_driver_cannot_read_or_write_owner_financial_views(self):
        protected_gets = [
            "/api/expense-summary/?month=2026-12",
            "/api/reports/?from=2026-12&to=2026-12",
            "/api/budgets/?month=2026-12",
            "/api/personal-debts/",
            "/api/financial-position/",
            "/api/financial-position/summary/?as_of=2026-12-31",
            "/api/kpis/summary/?from=2026-12&to=2026-12",
        ]
        protected_posts = [
            ("/api/personal-expenses/", {
                "day": "2026-12-31", "category": "chakula", "amount": 1000,
            }),
            ("/api/personal-debts/", {
                "creditor": "Fundi", "category": "fundi", "amount": 1000,
                "date_incurred": "2026-12-31",
            }),
            ("/api/financial-position/", {
                "as_of_date": "2026-12-31", "cash_balance": 1000,
            }),
        ]

        for staff in (self.manager, self.driver):
            self.client.force_authenticate(staff)
            for url in protected_gets:
                with self.subTest(user=staff.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.get("/api/personal-expenses/").data, [])
            for url, payload in protected_posts:
                with self.subTest(user=staff.username, url=url):
                    self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)

        self.assertEqual(PersonalExpense.objects.filter(owner=self.owner).count(), 1)
        self.assertEqual(PersonalDebt.objects.filter(owner=self.owner).count(), 1)
        self.assertEqual(FinancialPositionSnapshot.objects.filter(owner=self.owner).count(), 1)
