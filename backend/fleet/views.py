import datetime as _dt
import re
from io import BytesIO
from django.db.models import Q

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated, BasePermission
from rest_framework.response import Response
from rest_framework.serializers import ValidationError
from rest_framework.views import APIView

from core.throttles import LoginThrottle, RegisterThrottle
from core.token_utils import issue_device_session
from fleet.access import ScopedPermission, vehicles_for, role_of, membership_of
from fleet.engine import plan_month, months_between
from fleet.fees import makato_fee
from fleet.models import (
    Vehicle, WeekSetting, DriverPeriod, Return, LostDays, ManualLedgerEntry,
    PaymentRecord, ServiceRecord, TyreRecord, InsuranceRecord, PersonalExpense,
    Membership, UserProfile, Challenge, BudgetPlan, GoogleIdentity,
    DowntimeEvent, DriverReliabilityEvent, KPISetting, AssetRecord, DeviceSession,
)
from fleet.personal_debts import PersonalDebt, DebtPayment
from fleet.reports import build_report, build_budget_actuals
from fleet.serializers import (
    VehicleSerializer, DriverPeriodSerializer, ReturnSerializer, LostDaysSerializer,
    ManualLedgerEntrySerializer, PaymentRecordSerializer, ServiceRecordSerializer,
    TyreRecordSerializer, InsuranceRecordSerializer, PersonalExpenseSerializer,
    TeamMemberSerializer, ChallengeSerializer, DowntimeEventSerializer,
    DriverReliabilityEventSerializer, KPISettingSerializer, AssetRecordSerializer,
)
from fleet.services import build_config, vehicle_debt, debt_summary, serialize_entries, driver_period_balances


# ---------------------------------------------------------------- helpers

MAX_AVATAR_CHARS = 200_000
THEME_VALUES = {"light", "dark"}
BG_VALUES = {"adybajaj", "ocean", "emerald", "sunset", "violet"}
# Picha za kawaida pekee. SVG inaweza kubeba script, kwa hiyo inakataliwa.
_SAFE_IMAGE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$")
_MONTH = re.compile(r"^\d{4}-\d{2}$")
# Sehemu hizi ni za faragha: dereva wa sasa haoni za madereva wengine.
DRIVER_PRIVATE_FIELDS = ("email", "residence", "guarantor_name", "guarantor_phone")


def _is_safe_image(value):
    return bool(_SAFE_IMAGE.fullmatch(value))


def _normalize_business_logo(value):
    """Decode, inspect and re-encode a small raster logo; never trust its claimed MIME type."""
    if not value:
        return ""
    if not isinstance(value, str) or len(value) > MAX_AVATAR_CHARS:
        raise ValueError("Logo ni kubwa sana au si sahihi.")
    match = re.fullmatch(r"data:image/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/]+={0,2})", value)
    if not match:
        raise ValueError("Logo lazima iwe picha halisi ya PNG, JPG au WEBP.")
    try:
        import base64
        import warnings
        from PIL import Image

        raw = base64.b64decode(match.group(2), validate=True)
        if not raw or len(raw) > 120 * 1024:
            raise ValueError("Logo isizidi KB 120.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as probe:
                if probe.format not in {"PNG", "JPEG", "WEBP"}:
                    raise ValueError("Aina ya picha hairuhusiwi.")
                if getattr(probe, "n_frames", 1) != 1:
                    raise ValueError("Logo haiwezi kuwa picha inayojichezesha.")
                if probe.width < 1 or probe.height < 1 or probe.width > 2048 or probe.height > 2048 or probe.width * probe.height > 1_500_000:
                    raise ValueError("Vipimo vya logo ni vikubwa mno.")
                probe.verify()
            with Image.open(BytesIO(raw)) as source:
                has_alpha = source.mode in {"RGBA", "LA"} or "transparency" in source.info
                image = source.convert("RGBA" if has_alpha else "RGB")
                output = BytesIO()
                image.save(output, format="PNG" if has_alpha else "JPEG", optimize=True,
                           **({"compress_level": 9} if has_alpha else {"quality": 85, "progressive": True}))
        normalized = output.getvalue()
        if not normalized or len(normalized) > 120 * 1024:
            raise ValueError("Logo iliyosafishwa imezidi KB 120.")
        mime = "image/png" if has_alpha else "image/jpeg"
        return "data:" + mime + ";base64," + base64.b64encode(normalized).decode("ascii")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Faili la logo si picha salama au limeharibika.") from exc


def _parse_day(value, field):
    """A date typed on the Set Targets screen (YYYY-MM-DD). Empty means None."""
    if value in (None, ""):
        return None
    try:
        return _dt.date.fromisoformat(str(value))
    except ValueError:
        raise ValidationError({field: "Tarehe si sahihi. Tumia YYYY-MM-DD."})


def _profile(user):
    prof, _ = UserProfile.objects.get_or_create(user=user)
    return prof


def _require_owner(request):
    if role_of(request.user) != "owner":
        raise PermissionDenied("Owner pekee.")


class ConfirmMixin:
    """Driver signs a record for his own vehicle. Only the driver can confirm."""

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        if role_of(request.user) != "driver":
            raise PermissionDenied("Only the driver can confirm a record.")
        obj = self.get_object()
        obj.confirmed_at = timezone.now()
        obj.save(update_fields=["confirmed_at"])
        return Response(self.get_serializer(obj).data)


class OwnedVehicleMixin:
    """Every query is limited to vehicles the current user can see. Anyone else gets 404."""
    permission_classes = [ScopedPermission]
    manager_can_write = True

    def owned_vehicle(self, vehicle_id):
        return get_object_or_404(vehicles_for(self.request.user), pk=vehicle_id)


# ---------------------------------------------------------------- vehicles

class VehicleViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleSerializer
    permission_classes = [ScopedPermission]
    # Manager may edit settings of his OWN assigned vehicles. Create and delete stay owner-only.
    manager_can_write = True

    def get_serializer_class(self):
        if self.action in ("list", "retrieve") and role_of(self.request.user) != "owner":
            return VehiclePublicSerializer
        return VehicleSerializer

    def get_queryset(self):
        return vehicles_for(self.request.user).prefetch_related("driver_periods")

    def create(self, request, *args, **kwargs):
        _require_owner(request)
        return super().create(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        _require_owner(request)
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        # Owner ya gari haiwezi kubadilishwa kupitia API, hata na manager.
        serializer.save(owner=serializer.instance.owner)

    @action(detail=False, methods=["get"], url_path="debt-summaries")
    def debt_summaries(self, request):
        month = request.query_params.get("month")
        if not month or not _MONTH.match(month):
            raise ValidationError({"month": "Use YYYY-MM."})
        out = []
        for vehicle in self.get_queryset():
            entries = vehicle_debt(vehicle, month)
            month_entries = [e for e in entries if e.month == month]
            out.append({"vehicle_id": vehicle.id,
                        "summary": debt_summary(entries, month, vehicle),
                        "entries": serialize_entries(month_entries)})
        return Response(out)

    @action(detail=True, methods=["get"])
    def debt(self, request, pk=None):
        vehicle = self.get_object()
        month = request.query_params.get("month")
        if not month or not _MONTH.match(month):
            raise ValidationError({"month": "Use YYYY-MM."})
        entries = vehicle_debt(vehicle, month)
        month_entries = [e for e in entries if e.month == month]
        return Response({"summary": debt_summary(entries, month, vehicle),
                         "entries": serialize_entries(month_entries)})

    @action(detail=True, methods=["get", "post"], url_path="week-plan")
    def week_plan(self, request, pk=None):
        """GET ?month=YYYY-MM -> wiki 1..5 za mwezi huo na target zake.
        POST {month, week_number, active_days?, target?, start_date?, end_date?, note?}."""
        vehicle = self.get_object()
        if request.method == "GET":
            month = request.query_params.get("month", "")
            if not _MONTH.match(month):
                raise ValidationError({"month": "Use YYYY-MM."})
        else:
            month = str(request.data.get("month", ""))
            if not _MONTH.match(month):
                raise ValidationError({"month": "Use YYYY-MM."})
            try:
                week = int(request.data.get("week_number"))
            except (TypeError, ValueError):
                raise ValidationError({"week_number": "Namba ya wiki si sahihi."})
            if not 1 <= week <= 5:
                raise ValidationError({"week_number": "Wiki ni 1 hadi 5."})
            has_dates = "start_date" in request.data or "end_date" in request.data
            new_start = _parse_day(request.data.get("start_date"), "start_date")
            new_end = _parse_day(request.data.get("end_date"), "end_date")
            if has_dates and (new_start is None) != (new_end is None):
                raise ValidationError({"end_date": "Weka tarehe zote mbili: ya kuanza na ya kumaliza."})
            if new_start and new_end and new_end < new_start:
                raise ValidationError({"end_date": "Tarehe ya kumaliza iwe baada ya ya kuanza."})
            ws, _ = WeekSetting.objects.get_or_create(vehicle=vehicle, month=month, week_number=week)
            if has_dates:
                ws.start_date, ws.end_date = new_start, new_end
            if "note" in request.data:
                ws.note = str(request.data.get("note") or "").strip()[:300]

            if "active_days" in request.data:
                days = request.data.get("active_days")
                if days is None:
                    ws.active_days = None
                else:
                    if (not isinstance(days, list) or not days or len(set(days)) != len(days)
                            or any(not isinstance(d, int) or not 0 <= d <= 6 for d in days)):
                        raise ValidationError({"active_days": "Siku ziwe 0 hadi 6, bila kurudia, angalau moja."})
                    ws.active_days = sorted(days)

            if "target" in request.data:
                t = request.data.get("target")
                if t in (None, ""):
                    ws.target = None
                else:
                    try:
                        t = int(t)
                    except (TypeError, ValueError):
                        raise ValidationError({"target": "Target si namba sahihi."})
                    if t <= 0:
                        raise ValidationError({"target": "Target lazima iwe kubwa kuliko 0."})
                    ws.target = t

            if ws.active_days is None and ws.target is None and ws.start_date is None and not ws.note:
                ws.delete()
            else:
                ws.save()

        cfg = build_config(vehicle)
        lost = {(l.month, l.week_number): l.days for l in vehicle.lost_days.all()}
        return Response({"month": month, "weeks": plan_month(cfg, month, lost)})

    @action(detail=True, methods=["post"])
    def carry(self, request, pk=None):
        """Turn carry-over on or off for one month."""
        vehicle = self.get_object()
        month = request.data.get("month")
        carry = bool(request.data.get("carry", True))
        if not month or not _MONTH.match(str(month)):
            raise ValidationError({"month": "Use YYYY-MM."})
        months = set(vehicle.no_carry_months)
        if carry:
            months.discard(month)
        else:
            months.add(month)
        vehicle.no_carry_months = sorted(months)
        vehicle.save(update_fields=["no_carry_months"])
        return Response({"no_carry_months": vehicle.no_carry_months})


# ---------------------------------------------------------------- drivers and records

class DriverPeriodPublicSerializer(DriverPeriodSerializer):
    """Same as DriverPeriodSerializer, but without private contact and guarantor fields."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for field in DRIVER_PRIVATE_FIELDS:
            data.pop(field, None)
        return data


class VehiclePublicSerializer(VehicleSerializer):
    """VehicleSerializer for managers and drivers: driver_periods without private fields."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for period in data.get("driver_periods", []):
            for field in DRIVER_PRIVATE_FIELDS:
                period.pop(field, None)
        return data


class DriverPeriodViewSet(OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = DriverPeriodSerializer

    def get_serializer_class(self):
        # Reads by anyone but the owner use the redacted serializer. Writes need the full one.
        if self.action in ("list", "retrieve") and role_of(self.request.user) != "owner":
            return DriverPeriodPublicSerializer
        return DriverPeriodSerializer

    def get_queryset(self):
        return DriverPeriod.objects.filter(vehicle__in=vehicles_for(self.request.user))

    @transaction.atomic
    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        start = serializer.validated_data["from_date"]
        end = serializer.validated_data.get("to_date")
        future = DriverPeriod.objects.filter(vehicle=vehicle, from_date__gte=start)
        if end is None and future.exists():
            raise ValidationError({"from_date": "Kipindi hiki kinaingiliana na kipindi kingine cha dereva."})
        if end is not None and future.filter(from_date__lte=end).exists():
            raise ValidationError({"to_date": "Kipindi hiki kinaingiliana na kipindi kingine cha dereva."})
        previous = DriverPeriod.objects.filter(vehicle=vehicle, from_date__lt=start, to_date__isnull=True).order_by("-from_date").first()
        if previous:
            previous.to_date = start - _dt.timedelta(days=1)
            previous.save(update_fields=["to_date"])
        membership = Membership.objects.filter(role="driver", is_active=True, vehicles=vehicle).select_related("user").first()
        serializer.save(vehicle=vehicle, membership=membership)

    def perform_destroy(self, instance):
        if instance.returns.exists() or instance.manual_entries.exists() or instance.payment_records.exists():
            raise ValidationError("Kipindi hiki kina historia ya fedha; hakiwezi kufutwa.")
        instance.delete()


class ReturnViewSet(ConfirmMixin, OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = ReturnSerializer

    def get_queryset(self):
        qs = Return.objects.filter(vehicle__in=vehicles_for(self.request.user))
        v = self.request.query_params.get("vehicle")
        if v:
            if not v.isdigit() or int(v) <= 0:
                raise ValidationError({"vehicle": "Vehicle ID lazima iwe namba halali."})
            return qs.filter(vehicle_id=int(v))
        return qs

    def _driver_period_for(self, vehicle, day):
        return DriverPeriod.objects.filter(vehicle=vehicle, from_date__lte=day).filter(
            Q(to_date__isnull=True) | Q(to_date__gte=day)
        ).order_by("-from_date").first()

    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        day = serializer.validated_data["day"]
        period = self._driver_period_for(vehicle, day)
        serializer.save(vehicle=vehicle, driver_period=period, driver_name_snapshot=period.driver_name if period else "")

    def perform_update(self, serializer):
        vehicle = serializer.instance.vehicle
        day = serializer.validated_data.get("day", serializer.instance.day)
        period = self._driver_period_for(vehicle, day)
        serializer.save(driver_period=period, driver_name_snapshot=period.driver_name if period else "")


class LostDaysViewSet(OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = LostDaysSerializer

    def get_queryset(self):
        return LostDays.objects.filter(vehicle__in=vehicles_for(self.request.user))

    def perform_create(self, serializer):
        serializer.save(vehicle=self.owned_vehicle(self.request.data.get("vehicle")))


class ManualLedgerViewSet(ConfirmMixin, OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = ManualLedgerEntrySerializer

    def get_queryset(self):
        return ManualLedgerEntry.objects.filter(vehicle__in=vehicles_for(self.request.user))

    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        data = serializer.validated_data
        period = data.get("driver_period")
        if period and period.vehicle_id != vehicle.id:
            raise ValidationError({"driver_period": "Kipindi hiki si cha bajaji iliyochaguliwa."})
        if period is None:
            period = DriverPeriod.objects.filter(vehicle=vehicle, from_date__lte=data["day"]).filter(
                Q(to_date__isnull=True) | Q(to_date__gte=data["day"])
            ).order_by("-from_date").first()
        if data["kind"] in ("MANUAL_DEBT", "CARRY_OVER") and period and not (
            period.from_date <= data["day"] and (period.to_date is None or data["day"] <= period.to_date)
        ):
            raise ValidationError({"driver_period": "Deni jipya lazima liwekwe ndani ya kipindi cha kazi cha dereva huyo."})
        if data["kind"] == "MANUAL_PAYMENT" and period is None:
            raise ValidationError({"driver_period": "Chagua dereva ambaye deni lake unalipia."})
        serializer.save(vehicle=vehicle, driver_period=period, created_by=self.request.user)

    def perform_update(self, serializer):
        instance = serializer.instance
        period = serializer.validated_data.get("driver_period", instance.driver_period)
        if period and period.vehicle_id != instance.vehicle_id:
            raise ValidationError({"driver_period": "Kipindi hiki si cha bajaji iliyochaguliwa."})
        kind = serializer.validated_data.get("kind", instance.kind)
        day = serializer.validated_data.get("day", instance.day)
        if kind in ("MANUAL_DEBT", "CARRY_OVER") and period and not (
            period.from_date <= day and (period.to_date is None or day <= period.to_date)
        ):
            raise ValidationError({"driver_period": "Deni jipya lazima liwekwe ndani ya kipindi cha kazi cha dereva huyo."})
        if kind == "MANUAL_PAYMENT" and period is None:
            raise ValidationError({"driver_period": "Chagua dereva ambaye deni lake unalipia."})
        serializer.save()


class _VehicleChildViewSet(ConfirmMixin, OwnedVehicleMixin, viewsets.ModelViewSet):
    """Base for records that belong to a vehicle. Filter with ?vehicle=<id>."""
    model = None

    def get_queryset(self):
        qs = self.model.objects.filter(vehicle__in=vehicles_for(self.request.user))
        v = self.request.query_params.get("vehicle")
        return qs.filter(vehicle_id=v) if v else qs

    def perform_create(self, serializer):
        serializer.save(vehicle=self.owned_vehicle(self.request.data.get("vehicle")))


class PaymentRecordViewSet(_VehicleChildViewSet):
    model = PaymentRecord
    serializer_class = PaymentRecordSerializer

    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        data = serializer.validated_data
        period = data.get("driver_period")
        if period and period.vehicle_id != vehicle.id:
            raise ValidationError({"driver_period": "Kipindi hiki si cha bajaji iliyochaguliwa."})
        if data.get("payment_type") == "debt_payment" and period is None:
            period = DriverPeriod.objects.filter(vehicle=vehicle, from_date__lte=data["day"]).filter(
                Q(to_date__isnull=True) | Q(to_date__gte=data["day"])
            ).order_by("-from_date").first()
            if period is None:
                raise ValidationError({"driver_period": "Chagua dereva ambaye deni lake unalipia."})
        serializer.save(vehicle=vehicle, driver_period=period)

    def perform_update(self, serializer):
        instance = serializer.instance
        period = serializer.validated_data.get("driver_period", instance.driver_period)
        if period and period.vehicle_id != instance.vehicle_id:
            raise ValidationError({"driver_period": "Kipindi hiki si cha bajaji iliyochaguliwa."})
        payment_type = serializer.validated_data.get("payment_type", instance.payment_type)
        if payment_type == "debt_payment" and period is None:
            raise ValidationError({"driver_period": "Chagua dereva ambaye deni lake unalipia."})
        serializer.save()


class ServiceRecordViewSet(_VehicleChildViewSet):
    model = ServiceRecord
    serializer_class = ServiceRecordSerializer

    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        with transaction.atomic():
            service = serializer.save(vehicle=vehicle)
            if not service.is_paid:
                PersonalDebt.objects.create(
                    owner=vehicle.owner,
                    vehicle=vehicle,
                    vehicle_plate=vehicle.name,
                    category="service",
                    creditor=service.seller.strip() or "Muuzaji wa service",
                    description=service.tool or "Service",
                    amount=service.total,
                    date_incurred=service.day,
                    source_service=service,
                )

    def perform_update(self, serializer):
        with transaction.atomic():
            service = serializer.save()
            debt = PersonalDebt.objects.select_for_update().filter(source_service=service).first()
            if debt and service.is_paid:
                raise ValidationError({
                    "is_paid": "Service hii ina deni lililounganishwa. Lipa deni kupitia Madeni Yangu; usibadilishe hali ya service."
                })
            if debt:
                paid = debt.paid_total
                if service.total < paid:
                    raise ValidationError({"unit_price": "Jumla mpya haiwezi kuwa chini ya kiasi kilichokwisha lipwa."})
                debt.amount = service.total
                debt.date_incurred = service.day
                debt.creditor = service.seller.strip() or "Muuzaji wa service"
                debt.description = service.tool or "Service"
                debt.save(update_fields=["amount", "date_incurred", "creditor", "description"])
            elif not service.is_paid:
                PersonalDebt.objects.create(
                    owner=service.vehicle.owner,
                    vehicle=service.vehicle,
                    vehicle_plate=service.vehicle.name,
                    category="service",
                    creditor=service.seller.strip() or "Muuzaji wa service",
                    description=service.tool or "Service",
                    amount=service.total,
                    date_incurred=service.day,
                    source_service=service,
                )

    def perform_destroy(self, instance):
        with transaction.atomic():
            debts = list(PersonalDebt.objects.select_for_update().filter(source_service=instance))
            if any(debt.payments.exists() for debt in debts):
                raise ValidationError("Service hii ina historia ya malipo ya deni. Haiwezi kufutwa ili kulinda historia ya fedha.")
            instance.delete()


class TyreRecordViewSet(_VehicleChildViewSet):
    model = TyreRecord
    serializer_class = TyreRecordSerializer


class InsuranceRecordViewSet(_VehicleChildViewSet):
    model = InsuranceRecord
    serializer_class = InsuranceRecordSerializer

    def perform_destroy(self, instance):
        with transaction.atomic():
            payment_debt_ids = list(
                DebtPayment.objects.filter(insurance_record=instance).values_list("debt_id", flat=True)
            )
            generated = list(PersonalDebt.objects.select_for_update().filter(source_insurance=instance))
            if payment_debt_ids:
                list(PersonalDebt.objects.select_for_update().filter(pk__in=payment_debt_ids))
                raise ValidationError("Bima hii imetumika kulipa deni. Haiwezi kufutwa ili kulinda historia ya malipo.")
            if any(debt.payments.exists() for debt in generated):
                raise ValidationError("Bima hii ina deni lenye historia ya malipo. Haiwezi kufutwa.")
            instance.delete()


# ---------------------------------------------------------------- owner-only money views

class PersonalExpenseViewSet(viewsets.ModelViewSet):
    serializer_class = PersonalExpenseSerializer
    permission_classes = [ScopedPermission]
    manager_can_write = False

    def get_queryset(self):
        qs = PersonalExpense.objects.filter(owner=self.request.user)
        month = self.request.query_params.get("month")
        if month:
            if not _MONTH.match(month):
                raise ValidationError({"month": "Use YYYY-MM."})
            qs = qs.filter(day__year=int(month[:4]), day__month=int(month[5:7]))
        return qs

    def perform_create(self, serializer):
        data = serializer.validated_data
        amount = data.get("amount", 0)
        if data.get("category") == "makato":
            amount = makato_fee(data.get("makato_type", ""), data.get("transaction_amount") or 0)
        serializer.save(owner=self.request.user, amount=amount)


class BudgetPlanView(APIView):
    """Owner-only monthly budget targets, separated into business and personal."""
    permission_classes = [ScopedPermission]

    PERSONAL_CATEGORIES = {
        "binafsi", "chakula", "ofisi", "mgonjwa", "hospitali", "michango",
        "vocha", "umeme", "maji", "mavazi", "mengineyo", "makato",
    }
    BUSINESS_CATEGORIES = {"service", "tairi", "bima", "gov_tra", "gov_maegesho", "gov_wrong_parking", "gov_police", "serikali", "deni", "mengineyo"}

    def _validate_key(self, month, scope, category):
        if not _MONTH.match(str(month or "")):
            raise ValidationError({"month": "Tumia YYYY-MM."})
        allowed = self.BUSINESS_CATEGORIES if scope == "business" else self.PERSONAL_CATEGORIES if scope == "personal" else set()
        if category not in allowed:
            raise ValidationError({"category": "Aina ya bajeti si sahihi kwa kundi hili."})

    def get(self, request):
        _require_owner(request)
        month = request.query_params.get("month", "")
        if not _MONTH.match(month):
            raise ValidationError({"month": "Tumia YYYY-MM."})
        rows = BudgetPlan.objects.filter(owner=request.user, month=month)
        return Response([{"id": x.id, "month": x.month, "scope": x.scope, "category": x.category, "amount": x.amount} for x in rows])

    def post(self, request):
        _require_owner(request)
        month = str(request.data.get("month", ""))
        scope = str(request.data.get("scope", ""))
        category = str(request.data.get("category", ""))
        self._validate_key(month, scope, category)
        try:
            amount = int(request.data.get("amount"))
        except (TypeError, ValueError):
            raise ValidationError({"amount": "Weka kiasi sahihi."})
        if amount < 0 or amount > 9_000_000_000_000:
            raise ValidationError({"amount": "Kiasi lazima kiwe sifuri au zaidi."})
        obj, _ = BudgetPlan.objects.update_or_create(
            owner=request.user, month=month, scope=scope, category=category,
            defaults={"amount": amount},
        )
        return Response({"id": obj.id, "month": obj.month, "scope": obj.scope, "category": obj.category, "amount": obj.amount})

    def delete(self, request):
        _require_owner(request)
        month = request.query_params.get("month", "")
        scope = request.query_params.get("scope", "")
        category = request.query_params.get("category", "")
        self._validate_key(month, scope, category)
        BudgetPlan.objects.filter(owner=request.user, month=month, scope=scope, category=category).delete()
        return Response(status=204)


class ExpenseSummaryView(APIView):
    """Totals for the Matumizi tab: personal categories + vehicle-related totals for one month."""
    permission_classes = [ScopedPermission]

    def get(self, request):
        _require_owner(request)
        month = request.query_params.get("month")
        if not month or not _MONTH.match(month):
            return Response({"month": "Use YYYY-MM."}, status=400)
        y, m = int(month[:4]), int(month[5:7])
        owner = request.user
        cats = {k: 0 for k in ["binafsi", "chakula", "ofisi", "mgonjwa", "hospitali", "michango",
                               "vocha", "umeme", "maji", "mavazi", "mengineyo", "makato"]}
        for row in PersonalExpense.objects.filter(owner=owner, day__year=y, day__month=m).values("category").annotate(t=Sum("amount")):
            cats[row["category"]] = row["t"] or 0
        vehicles = owner.vehicles.all()
        service = sum(s.count * s.unit_price for s in ServiceRecord.objects.filter(vehicle__in=vehicles, day__year=y, day__month=m))
        tairi = TyreRecord.objects.filter(vehicle__in=vehicles, day__year=y, day__month=m).aggregate(t=Sum("amount"))["t"] or 0
        bima = InsuranceRecord.objects.filter(vehicle__in=vehicles, day__year=y, day__month=m).aggregate(t=Sum("amount"))["t"] or 0
        paid_actuals = build_budget_actuals(owner, month, month)
        malipo = sum(paid_actuals["business"].values())
        deni = ManualLedgerEntry.objects.filter(vehicle__in=vehicles, kind="MANUAL_DEBT", day__year=y, day__month=m).aggregate(t=Sum("amount"))["t"] or 0
        total = sum(cats.values())
        return Response({"month": month, "categories": cats, "vehicle": {
            "service": service, "tairi": tairi, "bima": bima, "deni": deni, "malipo": malipo},
            "total_personal": total})


class ReportView(APIView):
    """GET /api/reports/?from=YYYY-MM&to=YYYY-MM[&vehicle=<id>] for the signed-in owner only."""
    permission_classes = [ScopedPermission]

    def get(self, request):
        _require_owner(request)
        start = request.query_params.get("from", "")
        end = request.query_params.get("to", "")
        if not _MONTH.match(start) or not _MONTH.match(end) or start > end:
            return Response({"detail": "Use from=YYYY-MM and to=YYYY-MM, with from before to."}, status=400)
        if len(months_between(start, end)) > 36:
            return Response({"detail": "Choose 36 months or fewer."}, status=400)
        vid = request.query_params.get("vehicle")
        vehicle_id = None
        if vid:
            if not vid.isdigit():
                return Response({"detail": "Vehicle si sahihi."}, status=400)
            # Gari lazima liwe la owner huyu, vinginevyo 404.
            vehicle_id = get_object_or_404(vehicles_for(request.user), pk=int(vid)).id
        return Response(build_report(request.user, start, end, vehicle_id))


# ---------------------------------------------------------------- team

class FormerDriversView(APIView):
    """Owner-only archive of ended driver work periods and their independent debt balances."""
    permission_classes = [ScopedPermission]

    def get(self, request):
        _require_owner(request)
        periods = DriverPeriod.objects.filter(
            vehicle__owner=request.user, to_date__isnull=False
        ).select_related("vehicle", "membership").order_by("-to_date", "-id")
        balances = {}
        payload = []
        for period in periods:
            if period.vehicle_id not in balances:
                balances[period.vehicle_id] = driver_period_balances(
                    period.vehicle, timezone.localdate().strftime("%Y-%m")
                )
            summary = balances[period.vehicle_id].get(period.id, {
                "balance": 0, "debt_added": 0, "payments": 0, "entries": []
            })
            payload.append({
                "id": period.id,
                "driver_name": period.driver_name,
                "phone": period.phone,
                "vehicle_id": period.vehicle_id,
                "vehicle_name": period.vehicle.name,
                "from_date": period.from_date,
                "to_date": period.to_date,
                "reason": period.reason,
                "balance": summary["balance"],
                "debt_added": summary["debt_added"],
                "payments": summary["payments"],
                "income": list(period.returns.order_by("day").values(
                    "id", "day", "amount", "is_excess", "record_month", "week_number"
                )),
                "manual_debts": list(period.manual_entries.filter(
                    kind__in=["MANUAL_DEBT", "CARRY_OVER"]
                ).order_by("day").values("id", "kind", "day", "amount", "note")),
                "manual_payments": list(period.manual_entries.filter(
                    kind="MANUAL_PAYMENT"
                ).order_by("day").values("id", "kind", "day", "amount", "note")),
                "debt_payments": list(period.payment_records.filter(
                    payment_type="debt_payment"
                ).order_by("day").values("id", "day", "amount", "note")),
                "debt_entries": summary["entries"],
            })
        return Response(payload)


class TeamViewSet(viewsets.ViewSet):
    """Owner registers, lists and removes managers and drivers. Staff cannot use this."""
    permission_classes = [ScopedPermission]
    manager_can_write = False

    PROFILE_FIELDS = (
        "first_name", "middle_name", "last_name", "identity_type", "identity_number",
        "residence", "has_family", "witness_name", "witness_phone", "witness_nida",
        "witness_residence",
    )

    def _profile_for(self, membership):
        if membership.role == "driver" and membership.manager_profile_id:
            return membership.manager_profile
        return membership

    def _serialize(self, m):
        profile = self._profile_for(m)
        return {
            "id": m.id, "username": m.user.username, "role": m.role, "phone": m.phone,
            "full_name": " ".join(x for x in (profile.first_name, profile.middle_name, profile.last_name) if x).strip(),
            "first_name": profile.first_name, "middle_name": profile.middle_name, "last_name": profile.last_name,
            "identity_type": profile.identity_type, "identity_number": profile.identity_number,
            "residence": profile.residence, "has_family": profile.has_family,
            "witness_name": profile.witness_name, "witness_phone": profile.witness_phone,
            "witness_nida": profile.witness_nida, "witness_residence": profile.witness_residence,
            "manager_profile_id": m.manager_profile_id,
            "manager_profile_username": m.manager_profile.user.username if m.manager_profile_id else "",
            "vehicles": [{"id": v.id, "name": v.name} for v in m.vehicles.all()],
        }

    def list(self, request):
        _require_owner(request)
        rows = Membership.objects.filter(
            business_owner=request.user, is_active=True
        ).select_related("user", "manager_profile", "manager_profile__user").prefetch_related("vehicles")
        return Response([self._serialize(m) for m in rows])

    def _owned_vehicles(self, request, ids):
        rows = list(Vehicle.objects.select_for_update().filter(owner=request.user, id__in=ids))
        if len(rows) != len(set(ids)):
            raise ValidationError({"vehicles": "Kuna bajaji haipo kwenye biashara yako."})
        return rows

    def _check_driver_vehicle_availability(self, request, vehicles, exclude_membership=None):
        ids = [v.id for v in vehicles]
        if not ids:
            return
        conflicts = Membership.objects.filter(
            business_owner=request.user, role="driver", is_active=True, vehicles__id__in=ids
        )
        if exclude_membership is not None:
            conflicts = conflicts.exclude(pk=exclude_membership.pk)
        if conflicts.exists():
            raise ValidationError({"vehicles": "Bajaji hii tayari imepangiwa dereva mwingine. Chagua bajaji ambayo haijapangiwa."})

    def _resolve_manager_profile(self, request, data, role):
        profile_id = data.get("manager_profile_id")
        if role == "manager":
            return None
        if not profile_id:
            return None
        profile = get_object_or_404(
            Membership, pk=profile_id, business_owner=request.user,
            role="manager", is_active=True,
        )
        missing = [field for field in self.PROFILE_FIELDS if getattr(profile, field) in ("", None)]
        if missing:
            raise ValidationError({"manager_profile_id": "Kamilisha kwanza taarifa binafsi za akaunti ya Manager."})
        return profile

    def _save_profile(self, membership, data):
        # Identity/witness details are written only on Manager memberships.
        if membership.role != "manager":
            return
        for field in self.PROFILE_FIELDS:
            if field in data:
                setattr(membership, field, data[field])
        if "phone" in data:
            membership.phone = data["phone"]

    @transaction.atomic
    def create(self, request):
        _require_owner(request)
        ser = TeamMemberSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        User = get_user_model()
        candidate = User(username=d["username"])
        try:
            validate_password(d["password"], user=candidate)
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=400)

        existing = User.objects.filter(username=d["username"]).first()
        vehicles = self._owned_vehicles(request, d.get("vehicles", []))
        if d["role"] == "driver" and len(vehicles) != 1:
            return Response({"vehicles": "Dereva lazima apangiwe bajaji moja tu."}, status=400)
        if d["role"] == "driver":
            try:
                self._check_driver_vehicle_availability(request, vehicles)
            except ValidationError as exc:
                return Response(exc.detail, status=400)
        try:
            manager_profile = self._resolve_manager_profile(request, d, d["role"])
        except Exception:
            return Response({"manager_profile_id": "Chagua akaunti hai ya Manager ya mtu huyu."}, status=400)

        if existing:
            archived = Membership.objects.filter(
                user=existing, business_owner=request.user, role="driver", is_active=False
            ).first()
            if not archived or d["role"] != "driver":
                return Response({"username": "Jina hili limeshatumika."}, status=400)
            existing.set_password(d["password"])
            existing.is_active = True
            existing.save(update_fields=["password", "is_active"])
            archived.is_active = True
            archived.manager_profile = manager_profile
            archived.phone = d.get("phone", "")
            archived.save(update_fields=["is_active", "manager_profile", "phone"])
            archived.vehicles.set(vehicles)
            return Response({"id": archived.id, "username": existing.username,
                             "role": archived.role, "reactivated": True}, status=201)

        user = User.objects.create_user(username=d["username"], password=d["password"])
        m = Membership.objects.create(
            user=user, business_owner=request.user, role=d["role"],
            phone=d.get("phone", ""), manager_profile=manager_profile,
        )
        self._save_profile(m, d)
        m.save()
        m.vehicles.set(vehicles)
        return Response({"id": m.id, "username": user.username, "role": m.role}, status=201)

    def destroy(self, request, pk=None):
        _require_owner(request)
        m = get_object_or_404(Membership, pk=pk, business_owner=request.user)
        user = m.user
        m.is_active = False
        m.save(update_fields=["is_active"])
        user.is_active = False
        user.save(update_fields=["is_active"])
        if m.role == "driver":
            today = timezone.localdate()
            for vehicle in m.vehicles.all():
                period = DriverPeriod.objects.filter(
                    vehicle=vehicle, to_date__isnull=True
                ).order_by("-from_date").first()
                if period and period.from_date <= today and period.membership_id in (None, m.id):
                    period.membership = m
                    period.to_date = today
                    period.save(update_fields=["membership", "to_date"])
        Token.objects.filter(user=user).delete()
        DeviceSession.objects.filter(user=user).delete()
        return Response(status=204)

    @transaction.atomic
    def partial_update(self, request, pk=None):
        """Owner edits account credentials and assignments; account role remains fixed."""
        _require_owner(request)
        m = get_object_or_404(Membership, pk=pk, business_owner=request.user)
        d = request.data
        user = m.user
        if "username" in d:
            name = str(d.get("username") or "").strip()
            if not name:
                return Response({"username": "Jina haliwezi kuwa tupu."}, status=400)
            if name != user.username and get_user_model().objects.filter(username=name).exists():
                return Response({"username": "Jina hili limeshatumika."}, status=400)
            user.username = name[:150]
        password_changed = False
        if d.get("password"):
            pw = str(d["password"])
            try:
                validate_password(pw, user=user)
            except DjangoValidationError as exc:
                return Response({"password": list(exc.messages)}, status=400)
            user.set_password(pw)
            password_changed = True

        role = d.get("role", m.role)
        if role != m.role:
            return Response({"role": "Role ya akaunti haiwezi kubadilishwa. Sajili akaunti tofauti ya Manager au Driver."}, status=400)
        vehicles = None
        if "vehicles" in d:
            vehicles = self._owned_vehicles(request, d.get("vehicles") or [])
        selected = vehicles if vehicles is not None else list(m.vehicles.all())
        if role == "driver" and len(selected) != 1:
            return Response({"vehicles": "Dereva lazima awe na bajaji moja tu."}, status=400)
        if role == "driver":
            try:
                self._check_driver_vehicle_availability(request, selected, exclude_membership=m)
            except ValidationError as exc:
                return Response(exc.detail, status=400)
        if role == "driver" and "manager_profile_id" in d:
            try:
                m.manager_profile = self._resolve_manager_profile(request, d, role)
            except Exception:
                return Response({"manager_profile_id": "Chagua akaunti hai ya Manager ya mtu huyu."}, status=400)

        user.save()
        if password_changed:
            Token.objects.filter(user=user).delete()
            DeviceSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
        if "phone" in d:
            m.phone = str(d.get("phone") or "")[:20]
        if role == "manager":
            self._save_profile(m, d)
        m.save()
        if vehicles is not None:
            m.vehicles.set(vehicles)
        return Response(self._serialize(m))


# ---------------------------------------------------------------- profile and auth

class LogoutView(APIView):
    """Logout ya session ya kifaa hiki; legacy shared tokens hutolewa kwa muda wa mpito."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        session = request.auth if isinstance(request.auth, DeviceSession) else None
        if session is not None:
            session.revoked_at = timezone.now()
            session.save(update_fields=["revoked_at"])
        else:
            Token.objects.filter(user=request.user).delete()
        return Response(status=204)


class MeView(APIView):
    """Profile of the signed-in user (any role). GET reads, PATCH edits name, phone, photo and appearance."""
    permission_classes = [IsAuthenticated]

    def _payload(self, user):
        m = membership_of(user)
        p = _profile(user)
        linked_name = ""
        if m:
            name_source = m.manager_profile if m.role == "driver" and m.manager_profile_id else m
            linked_name = " ".join(
                x for x in (name_source.first_name, name_source.middle_name, name_source.last_name) if x
            ).strip()
        return {
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "role": role_of(user),
            "business_owner": m.business_owner.username if m else (user.username if role_of(user) == "owner" else ""),
            "full_name": linked_name or p.full_name or user.first_name,
            "business_name": (_profile(m.business_owner).business_name if m else (p.business_name if role_of(user) == "owner" else "")),
            "business_logo": (_profile(m.business_owner).business_logo if m else (p.business_logo if role_of(user) == "owner" else "")),
            "phone": p.phone or (m.phone if m else ""),
            "onboarding_complete": p.onboarding_complete if m is None and role_of(user) == "owner" else bool(m),
            "avatar": p.avatar,
            "theme": p.theme,
            "background": p.background,
            "accent": p.accent,
            "vehicles": [{"id": v.id, "name": v.name} for v in vehicles_for(user)],
        }

    def get(self, request):
        return Response(self._payload(request.user))

    def patch(self, request):
        if role_of(request.user) == "inactive":
            raise PermissionDenied("Akaunti hii ya timu imezimwa. Wasiliana na Owner.")
        p = _profile(request.user)
        m = membership_of(request.user)
        d = request.data
        if "first_name" in d:
            request.user.first_name = str(d.get("first_name") or "")[:150]
            request.user.save(update_fields=["first_name"])
        if "email" in d:
            new_email = str(d.get("email") or "").strip().lower()[:254]
            if new_email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", new_email):
                return Response({"email": "Andika email sahihi, mfano jina@mfano.com."}, status=400)
            if new_email != (request.user.email or "").lower():
                taken = get_user_model().objects.filter(username=new_email).exclude(pk=request.user.pk).exists() \
                    or get_user_model().objects.filter(email__iexact=new_email).exclude(pk=request.user.pk).exists()
                if taken:
                    return Response({"email": "Email hii tayari inatumika."}, status=400)
                # Owner login uses the email as username, so keep them in sync.
                if (request.user.username or "").lower() == (request.user.email or "").lower():
                    request.user.username = new_email
                request.user.email = new_email
                request.user.save(update_fields=["email", "username"])
        if "full_name" in d:
            p.full_name = str(d.get("full_name") or "")[:120]
        if "business_name" in d:
            if m:
                return Response({"business_name": "Owner pekee anaweza kubadilisha utambulisho wa biashara."}, status=403)
            p.business_name = str(d.get("business_name") or "")[:120]
        if "business_logo" in d:
            if m:
                return Response({"business_logo": "Owner pekee anaweza kubadilisha logo ya biashara."}, status=403)
            try:
                p.business_logo = _normalize_business_logo(str(d.get("business_logo") or ""))
            except ValueError as exc:
                return Response({"business_logo": str(exc)}, status=400)
        if "phone" in d:
            p.phone = str(d.get("phone") or "")[:20]
            if m:
                m.phone = p.phone
                m.save(update_fields=["phone"])
        if "avatar" in d:
            avatar = str(d.get("avatar") or "")
            if avatar and not _is_safe_image(avatar):
                return Response({"avatar": "Picha lazima iwe png, jpg, webp au gif."}, status=400)
            if len(avatar) > MAX_AVATAR_CHARS:
                return Response({"avatar": "Picha ni kubwa sana. Chagua picha ndogo."}, status=400)
            p.avatar = avatar
        if "theme" in d:
            if d["theme"] not in THEME_VALUES:
                return Response({"theme": "Chagua light au dark."}, status=400)
            p.theme = d["theme"]
        if "background" in d:
            if d["background"] not in BG_VALUES:
                return Response({"background": "Mandhari hii haipo."}, status=400)
            p.background = d["background"]
        if "accent" in d:
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(d["accent"])):
                return Response({"accent": "Rangi lazima iwe kama #f97316."}, status=400)
            p.accent = d["accent"]
        # Mark onboarding complete only after both required business details are present.
        if m is None and p.business_name.strip() and p.phone.strip():
            p.onboarding_complete = True
        p.save()
        return Response(self._payload(request.user))


# Jina la zamani, ili urls zilizopo zisivunjike.
MeProfileView = MeView


class ChallengeViewSet(viewsets.ModelViewSet):
    """Challenges. Anyone who can see a vehicle can report on it. Only owner and manager can solve."""
    serializer_class = ChallengeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Challenge.objects.filter(vehicle__in=vehicles_for(self.request.user)).select_related("vehicle", "created_by")
        status_q = self.request.query_params.get("status")
        vehicle = self.request.query_params.get("vehicle")
        if status_q in ("open", "resolved"):
            qs = qs.filter(status=status_q)
        if vehicle and vehicle.isdigit():
            qs = qs.filter(vehicle_id=int(vehicle))
        return qs

    def perform_create(self, serializer):
        vehicle = serializer.validated_data["vehicle"]
        if vehicle not in vehicles_for(self.request.user):
            raise PermissionDenied("Gari hili si lako.")
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def solve(self, request, pk=None):
        if role_of(request.user) not in ("owner", "manager"):
            raise PermissionDenied("Owner au manager pekee ndiye anaweza kutatua changamoto.")
        obj = self.get_object()
        obj.status = "resolved"
        obj.resolved_at = timezone.now()
        obj.resolved_by = request.user
        obj.save(update_fields=["status", "resolved_at", "resolved_by"])
        return Response(self.get_serializer(obj).data)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([RegisterThrottle])
def register_owner(request):
    """Owner self-registration with business details and strong username credentials."""
    d = request.data
    full_name = str(d.get("full_name") or "").strip()
    business_name = str(d.get("business_name") or "").strip()
    phone = str(d.get("phone") or "").strip()
    business_logo = str(d.get("business_logo") or "")
    username = str(d.get("username") or "").strip().lower()
    password = str(d.get("password") or "")

    if not all([full_name, business_name, phone, username, password]):
        return Response({"detail": "Jaza jina kamili, jina la kampuni, namba ya simu, username na password."}, status=400)
    try:
        business_logo = _normalize_business_logo(business_logo)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)
    if len(full_name) > 120 or len(business_name) > 120 or len(phone) > 20:
        return Response({"detail": "Baadhi ya taarifa zimezidi urefu unaoruhusiwa."}, status=400)
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        return Response({"detail": "Username iwe na herufi ndogo, namba, nukta, _ au -; urefu herufi 3 hadi 30."}, status=400)
    if len(password) < 8 or not re.search(r"[A-Z]", password) or not re.search(r"[a-z]", password) or not re.search(r"[0-9]", password) or not re.search(r"[^A-Za-z0-9]", password):
        return Response({"detail": "Password dhaifu. Tumia angalau herufi 8, herufi kubwa na ndogo, namba na alama maalumu."}, status=400)

    User = get_user_model()
    candidate = User(username=username)
    try:
        validate_password(password, user=candidate)
    except DjangoValidationError as exc:
        return Response({"password": list(exc.messages)}, status=400)

    if User.objects.filter(username__iexact=username).exists():
        return Response({"detail": "Username hii tayari imetumika. Chagua nyingine."}, status=409)
    try:
        with transaction.atomic():
            user = User.objects.create_user(username=username, email="", password=password)
            UserProfile.objects.create(
                user=user,
                full_name=full_name,
                business_name=business_name,
                business_logo=business_logo,
                phone=phone,
                onboarding_complete=True,
            )
            credentials = issue_device_session(user, request)
    except IntegrityError:
        return Response({"detail": "Username hii tayari imetumika. Chagua nyingine."}, status=409)
    return Response({**credentials, "username": user.username, "needs_onboarding": False}, status=201)



def verify_google_id_token(token):
    """Verify signature, issuer, expiry and audience using Google's maintained library."""
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2.id_token import verify_oauth2_token
    return verify_oauth2_token(token, GoogleRequest(), settings.GOOGLE_CLIENT_ID)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def google_owner_auth(request):
    """Google sign-in/registration for Owners only. Never links accounts by email alone."""
    if not settings.GOOGLE_CLIENT_ID:
        return Response({"detail": "Google Sign-In haijasanidiwa kwenye seva."}, status=503)

    credential = str(request.data.get("id_token") or "").strip()
    if not credential or len(credential) > 10000:
        return Response({"detail": "Google credential haipo au si sahihi."}, status=400)

    try:
        claims = verify_google_id_token(credential)
    except Exception:
        return Response({"detail": "Google token si sahihi au muda wake umeisha. Jaribu tena."}, status=401)

    email = str(claims.get("email") or "").strip().lower()
    google_sub = str(claims.get("sub") or "").strip()
    full_name = str(claims.get("name") or "").strip()[:120]
    if claims.get("email_verified") is not True or not email or not google_sub:
        return Response({"detail": "Google account lazima iwe na email iliyothibitishwa."}, status=403)

    identity = GoogleIdentity.objects.select_related("user").filter(google_sub=google_sub).first()
    if identity:
        if Membership.objects.filter(user=identity.user).exists():
            return Response({"detail": "Google Sign-In inaruhusiwa kwa Owner pekee."}, status=403)
        credentials = issue_device_session(identity.user, request)
        return Response({**credentials, "username": identity.user.username})

    User = get_user_model()
    if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
        return Response(
            {"detail": "Email hii tayari ina akaunti. Ingia kwa username na nenosiri la akaunti hiyo; hatuunganishi akaunti kwa email pekee."},
            status=409,
        )

    try:
        with transaction.atomic():
            user = User.objects.create_user(username=email, email=email)
            if full_name:
                user.first_name = full_name[:150]
                user.save(update_fields=["first_name"])
            UserProfile.objects.create(user=user, full_name=full_name, onboarding_complete=False)
            GoogleIdentity.objects.create(user=user, google_sub=google_sub, email=email)
            credentials = issue_device_session(user, request)
    except IntegrityError:
        return Response(
            {"detail": "Akaunti hii imeundwa tayari au email imetumika. Jaribu kuingia tena."},
            status=409,
        )
    return Response({**credentials, "username": user.username, "needs_onboarding": True}, status=201)




class OwnerManagerOnlyPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) in ("owner", "manager"))


class OwnerOnlyPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) == "owner")


class DowntimeEventViewSet(OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = DowntimeEventSerializer
    permission_classes = [OwnerManagerOnlyPermission]
    manager_can_write = True

    def get_queryset(self):
        qs = DowntimeEvent.objects.filter(vehicle__in=vehicles_for(self.request.user)).select_related("vehicle")
        vehicle = self.request.query_params.get("vehicle")
        return qs.filter(vehicle_id=vehicle) if vehicle else qs

    def perform_create(self, serializer):
        vehicle = self.owned_vehicle(self.request.data.get("vehicle"))
        start = serializer.validated_data["started_at"]
        end = serializer.validated_data.get("ended_at")
        overlap = DowntimeEvent.objects.filter(vehicle=vehicle).filter(Q(ended_at__isnull=True) | Q(ended_at__gt=start))
        if end is not None:
            overlap = overlap.filter(started_at__lt=end)
        if overlap.exists():
            raise ValidationError({"started_at": "Tukio hili linaingiliana na muda mwingine wa kusimama kwa chombo."})
        serializer.save(vehicle=vehicle, created_by=self.request.user)

    def perform_update(self, serializer):
        vehicle = serializer.instance.vehicle
        start = serializer.validated_data.get("started_at", serializer.instance.started_at)
        end = serializer.validated_data.get("ended_at", serializer.instance.ended_at)
        overlap = DowntimeEvent.objects.filter(vehicle=vehicle).exclude(pk=serializer.instance.pk).filter(
            Q(ended_at__isnull=True) | Q(ended_at__gt=start)
        )
        if end is not None:
            overlap = overlap.filter(started_at__lt=end)
        if overlap.exists():
            raise ValidationError({"started_at": "Tukio hili linaingiliana na muda mwingine wa kusimama kwa chombo."})
        serializer.save()


class DriverReliabilityEventViewSet(OwnedVehicleMixin, viewsets.ModelViewSet):
    serializer_class = DriverReliabilityEventSerializer
    permission_classes = [OwnerManagerOnlyPermission]
    manager_can_write = True
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = DriverReliabilityEvent.objects.filter(
            driver_period__vehicle__in=vehicles_for(self.request.user)
        ).select_related("driver_period", "driver_period__vehicle")
        vehicle = self.request.query_params.get("vehicle")
        return qs.filter(driver_period__vehicle_id=vehicle) if vehicle else qs

    def perform_create(self, serializer):
        period_id = serializer.validated_data["driver_period"].id
        period = get_object_or_404(
            DriverPeriod.objects.filter(vehicle__in=vehicles_for(self.request.user)), pk=period_id
        )
        serializer.save(driver_period=period, created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        if role_of(request.user) != "owner":
            raise PermissionDenied("Owner pekee ndiye anayeweza kuthibitisha tukio la dereva.")
        event = self.get_object()
        if event.status != "pending":
            raise ValidationError({"status": "Tukio hili tayari limepitiwa."})
        event.status = "confirmed"
        event.confirmed_by = request.user
        event.confirmed_at = timezone.now()
        event.save(update_fields=["status", "confirmed_by", "confirmed_at"])
        return Response(self.get_serializer(event).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if role_of(request.user) != "owner":
            raise PermissionDenied("Owner pekee ndiye anayeweza kukataa tukio la dereva.")
        event = self.get_object()
        if event.status != "pending":
            raise ValidationError({"status": "Tukio hili tayari limepitiwa."})
        event.status = "rejected"
        event.confirmed_by = request.user
        event.confirmed_at = timezone.now()
        event.save(update_fields=["status", "confirmed_by", "confirmed_at"])
        return Response(self.get_serializer(event).data)


class KPISettingViewSet(viewsets.ModelViewSet):
    serializer_class = KPISettingSerializer
    permission_classes = [OwnerOnlyPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return KPISetting.objects.filter(owner=self.request.user)

    @transaction.atomic
    def perform_create(self, serializer):
        code = serializer.validated_data["kpi_code"]
        start = serializer.validated_data["effective_from"]
        end = serializer.validated_data.get("effective_to")
        qs = KPISetting.objects.select_for_update().filter(owner=self.request.user, kpi_code=code)
        if qs.filter(effective_from__gte=start).exists():
            raise ValidationError({"effective_from": "Tarehe hii ipo kabla au ndani ya lengo jingine lililowekwa."})
        previous = qs.filter(effective_from__lt=start, effective_to__isnull=True).order_by("-effective_from").first()
        if previous:
            previous.effective_to = start - _dt.timedelta(days=1)
            previous.save(update_fields=["effective_to"])
        overlap = qs.filter(effective_from__lte=end or _dt.date.max).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=start)
        )
        if overlap.exists():
            raise ValidationError({"effective_from": "Kipindi cha lengo kinaingiliana na lengo jingine."})
        serializer.save(owner=self.request.user)


# ---------------------------------------------------------------- health check (cron-job.org)

from django.db import connection


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    # Haturudishi ujumbe wa exception kwa umma; logs zinabaki Render.
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return Response({"status": "ok", "database": "awake"}, status=200)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("health check failed")
        return Response({"status": "error"}, status=500)


class AssetRecordViewSet(viewsets.ModelViewSet):
    """Owner-only register for business assets; linked vehicles remain in the existing fleet table."""
    serializer_class = AssetRecordSerializer
    permission_classes = [OwnerOnlyPermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return AssetRecord.objects.filter(owner=self.request.user).select_related("vehicle")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        serializer.save(owner=self.request.user)
