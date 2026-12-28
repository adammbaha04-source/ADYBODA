from django.conf import settings
from django.db import models


class FinancialPositionSnapshot(models.Model):
    """Owner-entered combined business cash balance at a point in time (TZS)."""
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="financial_position_snapshots",
    )
    as_of_date = models.DateField()
    cash_balance = models.PositiveBigIntegerField()
    # Cumulative profit at the time this owner-confirmed balance was entered.
    # Null keeps legacy snapshots compatible.
    profit_baseline = models.BigIntegerField(null=True, blank=True)
    adjustment_reason = models.CharField(max_length=30, blank=True, default="")
    adjustment_note = models.CharField(max_length=300, blank=True, default="")
    adjustment_amount = models.PositiveBigIntegerField(default=0)
    matched_asset = models.ForeignKey(
        "fleet.AssetRecord", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="financial_position_adjustments",
    )
    matched_personal_expense = models.ForeignKey(
        "fleet.PersonalExpense", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="financial_position_adjustments",
    )
    note = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-as_of_date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "as_of_date"], name="uniq_owner_fin_position_date")
        ]
        indexes = [models.Index(fields=["owner", "as_of_date"], name="fleet_finpos_owner_date")]

    def __str__(self):
        return f"{self.owner_id} cash on {self.as_of_date}: {self.cash_balance}"
