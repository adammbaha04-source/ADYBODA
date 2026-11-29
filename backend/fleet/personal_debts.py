from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Sum


class PersonalDebt(models.Model):
    """Deni la mmiliki: service, malipo ya serikali, fundi au mengineyo."""

    CATEGORY_CHOICES = [
        ("service", "Madeni ya Service"),
        ("serikali", "Malipo ya Serikali"),
        ("fundi", "Madeni ya Fundi"),
        ("mengineyo", "Madeni Mengineyo"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="personal_debts",
    )
    creditor = models.CharField("Mdai (fundi/muuzaji/taasisi)", max_length=120)
    vehicle_plate = models.CharField("Gari", max_length=20, blank=True)
    category = models.CharField(
        "Aina", max_length=20, choices=CATEGORY_CHOICES, default="fundi"
    )
    description = models.CharField("Maelezo", max_length=255, blank=True)
    amount = models.PositiveIntegerField("Kiasi (TSh)")
    date_incurred = models.DateField("Tarehe ya deni")
    due_date = models.DateField("Tarehe ya mwisho ya kulipa", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date_incurred", "-id"]

    def __str__(self):
        return f"{self.creditor} - TSh {self.amount}"

    @property
    def paid_total(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or 0

    @property
    def balance(self):
        return max(self.amount - self.paid_total, 0)

    @property
    def status(self):
        if self.balance == 0:
            return "paid"
        if self.paid_total > 0:
            return "partial"
        return "unpaid"

    @property
    def is_overdue(self):
        return bool(self.due_date and self.balance > 0 and self.due_date < date.today())


class DebtPayment(models.Model):
    debt = models.ForeignKey(
        PersonalDebt, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.PositiveIntegerField("Kiasi kilicholipwa (TSh)")
    paid_on = models.DateField("Tarehe ya malipo")
    note = models.CharField("Maelezo", max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_on", "id"]

    def __str__(self):
        return f"{self.debt_id}: TSh {self.amount} on {self.paid_on}"
