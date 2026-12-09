from datetime import date

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from fleet.personal_debts import PersonalDebt

User = get_user_model()


class DebtPaymentSafetyTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("debt_owner", password="secret123")
        self.other_owner = User.objects.create_user("debt_other", password="secret123")
        self.client.force_authenticate(self.owner)
        self.debt = PersonalDebt.objects.create(
            owner=self.owner,
            creditor="Fundi",
            category="fundi",
            description="Matengenezo",
            amount=100000,
            date_incurred=date(2026, 12, 1),
        )
        self.pay_url = f"/api/personal-debts/{self.debt.id}/pay/"

    def test_owner_can_pay_debt_in_multiple_partial_installments(self):
        first = self.client.post(
            self.pay_url,
            {"amount": 30000, "paid_on": "2026-12-09", "note": "Awamu ya kwanza"},
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["paid_total"], 30000)
        self.assertEqual(first.data["balance"], 70000)

        second = self.client.post(
            self.pay_url,
            {"amount": 20000, "paid_on": "2026-12-10", "note": "Awamu ya pili"},
            format="json",
        )
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["paid_total"], 50000)
        self.assertEqual(second.data["balance"], 50000)
        self.assertEqual(len(second.data["payments"]), 2)

    def test_payment_cannot_exceed_remaining_balance(self):
        self.client.post(
            self.pay_url,
            {"amount": 80000, "paid_on": "2026-12-09"},
            format="json",
        )
        response = self.client.post(
            self.pay_url,
            {"amount": 30000, "paid_on": "2026-12-10"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.debt.refresh_from_db()
        self.assertEqual(self.debt.paid_total, 80000)
        self.assertEqual(self.debt.balance, 20000)

    def test_payment_must_be_positive(self):
        response = self.client.post(
            self.pay_url,
            {"amount": 0, "paid_on": "2026-12-09"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.debt.payments.count(), 0)

    def test_owner_cannot_pay_another_owners_debt(self):
        other_debt = PersonalDebt.objects.create(
            owner=self.other_owner,
            creditor="Mtoa huduma",
            category="mengineyo",
            amount=50000,
            date_incurred=date(2026, 12, 1),
        )
        response = self.client.post(
            f"/api/personal-debts/{other_debt.id}/pay/",
            {"amount": 10000, "paid_on": "2026-12-09"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(other_debt.payments.count(), 0)

    def test_fully_paid_debt_rejects_additional_payment(self):
        response = self.client.post(
            self.pay_url,
            {"amount": 100000, "paid_on": "2026-12-09"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        response = self.client.post(
            self.pay_url,
            {"amount": 1, "paid_on": "2026-12-10"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.debt.refresh_from_db()
        self.assertEqual(self.debt.paid_total, 100000)
        self.assertEqual(self.debt.balance, 0)
