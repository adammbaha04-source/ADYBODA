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

    GOV_CHOICES = [
        ("tra", "TRA"),
        ("bima", "Bima"),
        ("maegesho", "Maegesho"),
        ("wrong_parking", "Wrong Parking"),
        ("police", "Police Fine"),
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

    # --- Madeni ya serikali (migration 0018_government_debts) ---
    vehicle = models.ForeignKey(
        "fleet.Vehicle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="personal_debts",
    )
    gov_type = models.CharField(
        max_length=20, choices=GOV_CHOICES, blank=True, default=""
    )
    active_from = models.DateField(null=True, blank=True)
    daily_rate = models.PositiveIntegerField(null=True, blank=True)
    accrue_from = models.DateField(null=True, blank=True)
    allow_partial = models.BooleanField(default=False)
    source_insurance = models.ForeignKey(
        "fleet.InsuranceRecord",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="generated_debts",
    )
    source_service = models.ForeignKey(
        "fleet.ServiceRecord",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="generated_debts",
    )

    # --- Marekebisho ya mkono kwa Maegesho (migration 0019_maegesho_adjustment) ---
    adjustment = models.IntegerField(default=0)

    class Meta:
        ordering = ["-date_incurred", "-id"]

    def __str__(self):
        return f"{self.creditor} - TSh {self.amount}"

    @property
    def paid_total(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or 0

    @property
    def accrued(self):
        """Ushuru uliokusanyika kwa deni linalokua kila siku (Maegesho). 0 kwa deni la kawaida."""
        if not self.daily_rate or not self.accrue_from:
            return 0
        days = (date.today() - self.accrue_from).days + 1  # siku ya kuanza inahesabiwa
        return max(days, 0) * self.daily_rate

    @property
    def total_amount(self):
        """Jumla ya deni la leo: kiasi cha awali + ushuru uliokusanyika + marekebisho."""
        return max(self.amount + self.accrued + self.adjustment, 0)

    @property
    def balance(self):
        return max(self.total_amount - self.paid_total, 0)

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
    SOURCE_CHOICES = [
        ("collection", "Business collection"),
        ("owner_pocket", "Owner pocket"),
        ("other", "Other source"),
        ("unspecified", "Unspecified"),
    ]

    debt = models.ForeignKey(
        PersonalDebt, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.PositiveIntegerField("Kiasi kilicholipwa (TSh)")
    paid_on = models.DateField("Tarehe ya malipo")
    note = models.CharField("Maelezo", max_length=255, blank=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="unspecified")
    created_at = models.DateTimeField(auto_now_add=True)

    # Viungo vya malipo yaliyotoka kwenye fomu ya Payment au Insurance (migration 0018_government_debts)
    payment_record = models.ForeignKey(
        "fleet.PaymentRecord",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="debt_payments",
    )
    insurance_record = models.ForeignKey(
        "fleet.InsuranceRecord",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="debt_payments",
    )

    class Meta:
        ordering = ["paid_on", "id"]

    def __str__(self):
        return f"{self.debt_id}: TSh {self.amount} on {self.paid_on}"
