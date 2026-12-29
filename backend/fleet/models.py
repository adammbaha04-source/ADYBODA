import uuid

from django.conf import settings
from django.db import models


class Vehicle(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vehicles")
    name = models.CharField(max_length=32)
    legacy_id = models.CharField(max_length=64, blank=True, db_index=True)  # Firebase doc id
    vehicle_type = models.CharField(max_length=20, default="Bajaj")
    colour = models.CharField(max_length=30, blank=True, default="")
    engine_number = models.CharField(max_length=80, blank=True, default="")
    market_value = models.PositiveBigIntegerField(null=True, blank=True)
    capital_source = models.CharField(
        max_length=12,
        choices=[("profit", "Faida ya biashara"), ("loan", "Mkopo"), ("personal", "Akiba binafsi"), ("external", "Fedha za nje")],
        default="external",
    )
    profit_invested_amount = models.PositiveBigIntegerField(default=0)
    fleet_entry_date = models.DateField(null=True, blank=True)
    fleet_exit_date = models.DateField(null=True, blank=True)
    daily_target = models.PositiveIntegerField()              # TZS, whole shillings
    working_days_count = models.PositiveSmallIntegerField(default=6)
    include_week5 = models.BooleanField(default=False)
    no_carry_months = models.JSONField(default=list)          # ["2026-03", ...]
    # siku za kazi za kawaida, 0=Jumatatu ... 6=Jumapili. None = siku za mwanzo (working_days_count).
    active_days = models.JSONField(null=True, blank=True)
    # kipindi cha mapato (tarehe ya kuanza na ya mwisho). None = hakuna kikomo.
    income_start = models.DateField(null=True, blank=True)
    income_end = models.DateField(null=True, blank=True)
    # monthly limit on NEW debt, in TZS. None = no limit.
    debt_limit = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        unique_together = [("owner", "name")]

    def __str__(self):
        return self.name


class AssetRecord(models.Model):
    """Owner's asset register. Fleet vehicles link to existing Vehicle rows to avoid duplicates."""
    CATEGORIES = [
        ("vehicle", "Chombo"),
        ("equipment", "Vifaa"),
        ("property", "Majengo/Ardhi"),
        ("other", "Mali nyingine"),
    ]
    DEPRECIATION_METHODS = [("straight_line", "Straight line"), ("none", "No depreciation")]
    STATUSES = [("active", "Active"), ("disposed", "Disposed")]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="asset_records")
    vehicle = models.OneToOneField("Vehicle", null=True, blank=True, on_delete=models.SET_NULL, related_name="asset_record")
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=16, choices=CATEGORIES)
    asset_code = models.CharField(max_length=40, blank=True, default="")
    acquisition_date = models.DateField()
    acquisition_cost = models.PositiveBigIntegerField()
    residual_value = models.PositiveBigIntegerField(default=0)
    useful_life_months = models.PositiveSmallIntegerField(null=True, blank=True)
    depreciation_method = models.CharField(max_length=16, choices=DEPRECIATION_METHODS, default="straight_line")
    status = models.CharField(max_length=10, choices=STATUSES, default="active")
    disposed_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-acquisition_date", "name"]
        indexes = [models.Index(fields=["owner", "category", "status"], name="fleet_asset_owner_status")]

    def book_value(self, as_of=None):
        from datetime import date
        as_of = as_of or date.today()
        if self.status == "disposed" and self.disposed_date and self.disposed_date <= as_of:
            return 0
        if self.depreciation_method == "none" or not self.useful_life_months:
            return int(self.acquisition_cost)
        months = max(0, (as_of.year - self.acquisition_date.year) * 12 + as_of.month - self.acquisition_date.month - (as_of.day < self.acquisition_date.day))
        monthly = (self.acquisition_cost - self.residual_value) / self.useful_life_months
        return max(int(self.residual_value), int(round(self.acquisition_cost - monthly * months)))


class WeekSetting(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="week_settings")
    month = models.CharField(max_length=7)                      # "2026-10"
    week_number = models.PositiveSmallIntegerField()            # 1..5
    active_days = models.JSONField(null=True, blank=True)       # None = tumia siku za gari
    target = models.PositiveIntegerField(null=True, blank=True) # None = kiotomatiki
    start_date = models.DateField(null=True, blank=True)        # None = tarehe za kiotomatiki
    end_date = models.DateField(null=True, blank=True)          # None = tarehe za kiotomatiki
    note = models.CharField(max_length=300, blank=True, default="")  # sababu ya target kupungua

    class Meta:
        unique_together = [("vehicle", "month", "week_number")]


class DriverPeriod(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="driver_periods")
    driver_name = models.CharField(max_length=80, blank=True)  # blank = vehicle without driver
    phone = models.CharField(max_length=20, blank=True)
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)  # inclusive; None = current/open period
    email = models.EmailField(blank=True, default="")
    residence = models.CharField(max_length=160, blank=True, default="")         # anapoishi
    guarantor_name = models.CharField(max_length=80, blank=True, default="")     # jina la mdhamini
    guarantor_phone = models.CharField(max_length=20, blank=True, default="")    # simu ya mdhamini
    reason = models.CharField(max_length=120, blank=True, default="")            # kwa nini alibadilishwa
    membership = models.ForeignKey("Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="driver_periods")

    class Meta:
        ordering = ["from_date"]


class Return(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="returns")
    driver_period = models.ForeignKey(DriverPeriod, null=True, blank=True, on_delete=models.SET_NULL, related_name="returns")
    driver_name_snapshot = models.CharField(max_length=80, blank=True, default="")
    day = models.DateField()
    amount = models.PositiveIntegerField()
    is_excess = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    record_month = models.CharField(max_length=7, blank=True)   # "2026-10"
    week_number = models.PositiveSmallIntegerField(null=True, blank=True)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)


class LostDays(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="lost_days")
    month = models.CharField(max_length=7)                    # "2026-09"
    week_number = models.PositiveSmallIntegerField()
    days = models.PositiveSmallIntegerField()
    note = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        unique_together = [("vehicle", "month", "week_number")]


class ManualLedgerEntry(models.Model):
    """Entries typed in by hand: manual debt, manual payment, opening carry-over."""
    KINDS = [("MANUAL_DEBT", "Kakopa"), ("MANUAL_PAYMENT", "Malipo ya Deni"), ("CARRY_OVER", "Deni lililobaki")]
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="manual_entries")
    driver_period = models.ForeignKey(DriverPeriod, null=True, blank=True, on_delete=models.SET_NULL, related_name="manual_entries")
    kind = models.CharField(max_length=20, choices=KINDS)
    day = models.DateField()
    amount = models.PositiveIntegerField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    confirmed_at = models.DateTimeField(null=True, blank=True)


class PaymentRecord(models.Model):
    """Payments from the old app's "Add Payment" form. Only debt_payment reduces debt.

    Government payments (TRA, parking, fines) may have a period (start_date and end_date).
    When both dates are set, is_paid is False and end_date has passed, the amount
    becomes debt from the next day. The debt is computed, never stored."""
    TYPES = [
        ("TRA", "TRA Taxes"),
        ("maegesho", "Maegesho (Parking)"),
        ("wrong_parking", "Wrong Parking Fine"),
        ("police", "Police Fine"),
        ("debt_payment", "Malipo ya Deni"),
    ]
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="payment_records")
    driver_period = models.ForeignKey(DriverPeriod, null=True, blank=True, on_delete=models.SET_NULL, related_name="payment_records")
    day = models.DateField()
    payment_type = models.CharField(max_length=20, choices=TYPES)
    amount = models.PositiveIntegerField()
    note = models.CharField(max_length=200, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_paid = models.BooleanField(default=True)

    class Meta:
        ordering = ["day", "id"]


class ServiceRecord(models.Model):
    """Service / Service ya Pamoja: tool, count, unit price, seller."""
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="service_records")
    day = models.DateField()
    tool = models.CharField(max_length=80, blank=True)
    count = models.PositiveIntegerField(default=1)
    unit_price = models.PositiveIntegerField(default=0)
    seller = models.CharField(max_length=80, blank=True)
    note = models.CharField(max_length=200, blank=True)
    is_paid = models.BooleanField(default=True)

    @property
    def total(self) -> int:
        return self.count * self.unit_price

    class Meta:
        ordering = ["day", "id"]


class TyreRecord(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="tyre_records")
    day = models.DateField()
    tyre_number = models.CharField(max_length=40, blank=True)
    amount = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=200, blank=True)
    retired_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["day", "id"]


class InsuranceRecord(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="insurance_records")
    day = models.DateField()
    insurance_type = models.CharField(max_length=60, blank=True)
    amount = models.PositiveIntegerField(default=0)
    months = models.PositiveSmallIntegerField(default=12)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["day", "id"]


class PersonalExpense(models.Model):
    """Owner's personal spending (Matumizi) and deductions (Makato). Owner-level, not per vehicle."""
    CATEGORIES = [
        ("binafsi", "Binafsi"), ("chakula", "Chakula"), ("ofisi", "Ofisi"),
        ("mgonjwa", "Mgonjwa"), ("hospitali", "Hospitali"), ("michango", "Michango"),
        ("vocha", "Vocha"), ("umeme", "Umeme"), ("maji", "Maji"), ("mavazi", "Mavazi"),
        ("mengineyo", "Mengineyo"), ("makato", "Makato"),
    ]
    MAKATO_TYPES = [("pesafasta", "Pesafasta"), ("atm", "ATM"), ("mitandao", "Mitandao ya Simu")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="personal_expenses")
    day = models.DateField()
    category = models.CharField(max_length=20, choices=CATEGORIES)
    amount = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=200, blank=True)
    makato_type = models.CharField(max_length=20, blank=True)
    transaction_amount = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["day", "id"]


class BudgetPlan(models.Model):
    """Monthly budget target, separated into business and personal spending."""
    SCOPES = [("business", "Biashara"), ("personal", "Binafsi")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="budget_plans")
    month = models.CharField(max_length=7)  # YYYY-MM
    scope = models.CharField(max_length=10, choices=SCOPES)
    category = models.CharField(max_length=30)
    amount = models.PositiveBigIntegerField(default=0)

    class Meta:
        unique_together = [("owner", "month", "scope", "category")]
        ordering = ["scope", "category"]


class Membership(models.Model):
    """A manager or driver who works for one owner (business_owner)."""
    ROLES = [("manager", "Manager"), ("driver", "Driver")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership")
    business_owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team")
    role = models.CharField(max_length=10, choices=ROLES)
    phone = models.CharField(max_length=20, blank=True)
    # Private driver registration details; owner-only TeamViewSet controls access.
    first_name = models.CharField(max_length=80, blank=True, default="")
    middle_name = models.CharField(max_length=80, blank=True, default="")
    last_name = models.CharField(max_length=80, blank=True, default="")
    identity_type = models.CharField(max_length=12, blank=True, default="", choices=[("nida", "NIDA"), ("licence", "Leseni")])
    identity_number = models.CharField(max_length=40, blank=True, default="")
    residence = models.CharField(max_length=160, blank=True, default="")
    has_family = models.BooleanField(null=True, blank=True)
    witness_name = models.CharField(max_length=160, blank=True, default="")
    witness_phone = models.CharField(max_length=20, blank=True, default="")
    witness_nida = models.CharField(max_length=40, blank=True, default="")
    witness_residence = models.CharField(max_length=160, blank=True, default="")
    # Driver account may point to the same person's separate Manager account.
    manager_profile = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="linked_driver_accounts",
    )
    vehicles = models.ManyToManyField(Vehicle, blank=True, related_name="members")
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class UserProfile(models.Model):
    """Profile and appearance settings for any signed-in user (owner, manager or driver)."""
    THEMES = [("light", "Light"), ("dark", "Dark")]
    BACKGROUNDS = [("adybajaj", "AdyBajaj"), ("ocean", "Ocean"), ("emerald", "Emerald"), ("sunset", "Sunset"), ("violet", "Violet")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=120, blank=True)
    business_name = models.CharField(max_length=120, blank=True)
    business_logo = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    # Existing accounts remain complete; only newly registered owners opt into onboarding.
    onboarding_complete = models.BooleanField(default=True)
    avatar = models.TextField(blank=True)            # small image as a data URL (max ~200 KB, checked in the API)
    theme = models.CharField(max_length=10, choices=THEMES, default="light")
    background = models.CharField(max_length=20, choices=BACKGROUNDS, default="adybajaj")
    accent = models.CharField(max_length=7, default="#f97316")


class Challenge(models.Model):
    """Problem report. Driver/manager/owner create it; owner or manager solves it; driver sees 'resolved'."""
    STATUS = [("open", "Open"), ("resolved", "Resolved")]
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="challenges")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="challenges_made")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="open")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="challenges_solved")

    class Meta:
        ordering = ["-created_at", "-id"]


# Madeni Yangu (deni la mmiliki kwa mafundi na vifaa). Imeongezwa hapa ili Django iitambue modeli.
from fleet.personal_debts import PersonalDebt, DebtPayment  # noqa: E402, F401


class MaintenanceSchedule(models.Model):
    """Planned mechanical maintenance; separate from completed ServiceRecord expenses."""
    MAINTENANCE_TYPES = [("preventive", "Preventive"), ("corrective", "Corrective"), ("unspecified", "Unspecified")]
    maintenance_type = models.CharField(max_length=12, choices=MAINTENANCE_TYPES, default="unspecified")
    STATUS = [
        ("scheduled", "Scheduled"),
        ("in_progress", "In progress"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]
    CATEGORIES = [
        ("engine", "Engine maintenance"),
        ("oil", "Engine oil change"),
        ("brakes", "Brake system"),
        ("tyres", "Tyres and wheels"),
        ("electrical", "Electrical system"),
        ("suspension", "Suspension"),
        ("transmission", "Clutch and transmission"),
        ("inspection", "General inspection"),
        ("other", "Other repairs"),
    ]
    REPEAT_CHOICES = [
        ("none", "One time"),
        ("weekly", "Weekly"),
        ("monthly", "Monthly"),
        ("custom", "Custom interval"),
    ]
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="maintenance_schedules")
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORIES, default="other")
    scheduled_date = models.DateField(db_index=True)
    repeat_type = models.CharField(max_length=10, choices=REPEAT_CHOICES, default="none")
    repeat_interval = models.PositiveSmallIntegerField(default=1)
    estimated_cost = models.PositiveBigIntegerField(default=0)
    actual_cost = models.PositiveBigIntegerField(null=True, blank=True)
    mechanic = models.CharField(max_length=100, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, choices=STATUS, default="scheduled", db_index=True)
    completed_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="maintenance_schedules_created")
    service_record = models.OneToOneField("ServiceRecord", null=True, blank=True, on_delete=models.SET_NULL, related_name="maintenance_schedule")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_date", "id"]
        indexes = [
            models.Index(fields=["vehicle", "scheduled_date"], name="fleet_maint_vehicle_date"),
            models.Index(fields=["status", "scheduled_date"], name="fleet_maint_status_date"),
        ]

    def __str__(self):
        return f"{self.vehicle.name}: {self.title} ({self.scheduled_date})"


class DowntimeEvent(models.Model):
    """A documented period when a vehicle was unavailable for business operations."""
    CATEGORIES = [
        ("breakdown", "Breakdown"),
        ("maintenance", "Maintenance"),
        ("accident", "Accident"),
        ("other", "Other"),
    ]
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="downtime_events")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    category = models.CharField(max_length=16, choices=CATEGORIES)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at", "-id"]
        indexes = [models.Index(fields=["vehicle", "started_at"], name="fleet_down_vehicle_start")]


class DriverReliabilityEvent(models.Model):
    """Evidence-backed driver event. Only confirmed events contribute to reliability KPIs."""
    EVENT_TYPES = [
        ("late_handover", "Late handover"),
        ("missed_collection", "Missed collection"),
        ("vehicle_incident", "Vehicle incident"),
        ("confirmed_breach", "Confirmed agreement breach"),
    ]
    SEVERITIES = [("low", "Low"), ("medium", "Medium"), ("high", "High")]
    STATUSES = [("pending", "Pending"), ("confirmed", "Confirmed"), ("rejected", "Rejected")]
    driver_period = models.ForeignKey(DriverPeriod, on_delete=models.PROTECT, related_name="reliability_events")
    event_date = models.DateField()
    event_type = models.CharField(max_length=24, choices=EVENT_TYPES)
    severity = models.CharField(max_length=8, choices=SEVERITIES, default="medium")
    evidence = models.TextField()
    status = models.CharField(max_length=10, choices=STATUSES, default="pending")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="driver_events_created")
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="driver_events_confirmed")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-event_date", "-id"]
        indexes = [models.Index(fields=["driver_period", "event_date"], name="fleet_driver_event_date")]


class KPISetting(models.Model):
    """Owner-defined KPI target with effective dates so historical benchmarks remain stable."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kpi_settings")
    kpi_code = models.CharField(max_length=48)
    target_value = models.DecimalField(max_digits=14, decimal_places=4)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kpi_code", "-effective_from"]
        unique_together = [("owner", "kpi_code", "effective_from")]


class GoogleIdentity(models.Model):
    """Verified Google subject linked to one Owner account; email is not the identity key."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="google_identity")
    google_sub = models.CharField(max_length=255, unique=True)
    email = models.EmailField(max_length=254)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Google identity for {self.user.username}"


class AuthTokenExpiry(models.Model):
    """Expiry metadata for newly issued DRF tokens; missing rows identify legacy tokens."""
    token = models.OneToOneField("authtoken.Token", on_delete=models.CASCADE, primary_key=True, related_name="expiry")
    expires_at = models.DateTimeField(db_index=True)


# Phase 2C: point-in-time business cash balance.
from fleet.financial_position import FinancialPositionSnapshot  # noqa: E402, F401


class AiUsageEvent(models.Model):
    """Metadata-only audit of Groq Free Tier usage; never stores prompts or API keys."""
    STATUSES = [
        ("success", "Success"),
        ("rate_limited", "Rate limited"),
        ("http_error", "HTTP error"),
        ("network_error", "Network error"),
    ]
    feature = models.CharField(max_length=32, db_index=True)
    model = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUSES, db_index=True)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["created_at", "status"], name="fleet_ai_usage_date_status")]


class MaintenanceNotification(models.Model):
    """Persistent reminder for one user and one maintenance event."""
    KINDS = [("upcoming", "Three days before"), ("due_today", "Due today"), ("overdue", "Overdue")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="maintenance_notifications")
    maintenance = models.ForeignKey(MaintenanceSchedule, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=16, choices=KINDS)
    event_date = models.DateField()
    title = models.CharField(max_length=140)
    body = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "maintenance", "kind", "event_date"], name="fleet_maint_notif_once")]
        indexes = [models.Index(fields=["user", "read_at", "created_at"], name="fleet_notif_user_read")]


class PushSubscription(models.Model):
    """Browser Push API subscription and encryption keys for a signed-in user."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.TextField(unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]


class DeviceSession(models.Model):
    """One revocable, rotating authentication session per browser/device."""
    session_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_sessions")
    device_id = models.CharField(max_length=100, db_index=True)
    device_name = models.CharField(max_length=120, blank=True, default="")
    access_token_hash = models.CharField(max_length=64, unique=True)
    refresh_token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(db_index=True)
    refresh_expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-last_seen_at"]
