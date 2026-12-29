from rest_framework import serializers
from django.db import transaction
from fleet.models import (Vehicle, DriverPeriod, Return, LostDays, ManualLedgerEntry,
                          PaymentRecord, ServiceRecord, TyreRecord, InsuranceRecord,
                          DowntimeEvent, DriverReliabilityEvent, KPISetting, AssetRecord)


class DriverPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DriverPeriod
        fields = ["id", "driver_name", "phone", "from_date", "to_date", "email", "residence",
                  "guarantor_name", "guarantor_phone", "reason"]

    def validate(self, attrs):
        start = attrs.get("from_date", getattr(self.instance, "from_date", None))
        end = attrs.get("to_date", getattr(self.instance, "to_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"to_date": "Tarehe ya mwisho haiwezi kuwa kabla ya tarehe ya kuanza."})
        if self.instance and (self.instance.returns.exists() or self.instance.manual_entries.exists() or self.instance.payment_records.exists()):
            if "from_date" in attrs and attrs["from_date"] != self.instance.from_date:
                raise serializers.ValidationError({"from_date": "Historia ya dereva yenye miamala haiwezi kuhamishwa."})
            if "to_date" in attrs and attrs["to_date"] != self.instance.to_date:
                raise serializers.ValidationError({"to_date": "Historia ya dereva yenye miamala haiwezi kubadilishwa."})
        return attrs


class VehicleSerializer(serializers.ModelSerializer):
    driver_periods = DriverPeriodSerializer(many=True, read_only=True)
    driver_account = serializers.SerializerMethodField()
    acquisition_date = serializers.DateField(write_only=True, required=False)
    acquisition_cost = serializers.IntegerField(write_only=True, required=False, min_value=1)
    residual_value = serializers.IntegerField(write_only=True, required=False, min_value=0)
    useful_life_months = serializers.IntegerField(write_only=True, required=False, allow_null=True, min_value=1)
    depreciation_method = serializers.ChoiceField(write_only=True, choices=AssetRecord.DEPRECIATION_METHODS, required=False)
    capital_source = serializers.ChoiceField(choices=[("profit", "Faida ya biashara"), ("loan", "Mkopo"), ("personal", "Akiba binafsi"), ("external", "Fedha za nje")], required=False)
    profit_invested_amount = serializers.IntegerField(min_value=0, required=False)

    class Meta:
        model = Vehicle
        fields = ["id", "name", "vehicle_type", "colour", "engine_number", "market_value", "fleet_entry_date", "fleet_exit_date", "daily_target", "working_days_count",
                  "include_week5", "no_carry_months", "driver_periods",
                  "active_days", "income_start", "income_end", "driver_account",
                  "debt_limit", "acquisition_date", "acquisition_cost", "residual_value",
                  "useful_life_months", "depreciation_method", "capital_source", "profit_invested_amount"]
        read_only_fields = ["no_carry_months"]

    @transaction.atomic
    def create(self, validated_data):
        asset_fields = {
            key: validated_data.pop(key) for key in (
                "acquisition_date", "acquisition_cost", "residual_value",
                "useful_life_months", "depreciation_method"
            ) if key in validated_data
        }
        vehicle = super().create(validated_data)
        if asset_fields:
            AssetRecord.objects.create(
                owner=vehicle.owner, vehicle=vehicle, name=vehicle.name,
                category="vehicle", asset_code=vehicle.name,
                acquisition_date=asset_fields["acquisition_date"],
                acquisition_cost=asset_fields["acquisition_cost"],
                residual_value=asset_fields.get("residual_value", 0),
                useful_life_months=asset_fields.get("useful_life_months", 60),
                depreciation_method=asset_fields.get("depreciation_method", "straight_line"),
            )
        return vehicle

    def get_driver_account(self, obj):
        """Profile ya dereva aliyesajiliwa kwenye gari hili (jina, simu, picha). None kama hakuna."""
        from fleet.models import Membership, UserProfile
        m = Membership.objects.filter(role="driver", is_active=True, vehicles=obj).select_related("user", "manager_profile").first()
        if m is None:
            return None
        p = UserProfile.objects.filter(user=m.user).first()
        manager_name = ""
        if m.manager_profile_id:
            manager_name = " ".join(
                x for x in (m.manager_profile.first_name, m.manager_profile.middle_name, m.manager_profile.last_name) if x
            ).strip()
        return {
            "username": m.user.username,
            "full_name": manager_name or (p.full_name if p and p.full_name else "") or m.user.first_name,
            "phone": (p.phone if p and p.phone else "") or m.phone,
            "avatar": p.avatar if p and p.avatar else "",
        }

    def validate_daily_target(self, value):
        if value <= 0:
            raise serializers.ValidationError("Daily target must be greater than 0.")
        return value

    def validate_debt_limit(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Debt limit must be greater than 0.")
        return value

    def validate_active_days(self, value):
        if value is None:               # null = rudi kwenye siku za kawaida za gari
            return None
        if not value or len(set(value)) != len(value) or any(not (0 <= d <= 6) for d in value):
            raise serializers.ValidationError(
                "Siku ziwe namba 0 (Jumatatu) hadi 6 (Jumapili), bila kurudia, na angalau moja.")
        return sorted(value)

    def validate(self, attrs):
        has_date = "acquisition_date" in attrs
        has_cost = "acquisition_cost" in attrs
        has_asset_detail = any(key in attrs for key in (
            "acquisition_date", "acquisition_cost", "residual_value",
            "useful_life_months", "depreciation_method"
        ))
        if has_date != has_cost or (has_asset_detail and not (has_date and has_cost)):
            raise serializers.ValidationError({"acquisition_cost": "Weka tarehe ya kununua na bei ya kununulia kwa pamoja ili kusajili mali."})
        if attrs.get("capital_source", getattr(self.instance, "capital_source", "external")) != "profit":
            attrs["profit_invested_amount"] = 0
        elif has_cost:
            attrs["profit_invested_amount"] = attrs.get("profit_invested_amount", attrs["acquisition_cost"])
            if attrs["profit_invested_amount"] > attrs["acquisition_cost"]:
                raise serializers.ValidationError({"profit_invested_amount": "Kiasi kilichotoka kwenye faida hakiwezi kuzidi bei ya ununuzi."})
        if has_cost and attrs.get("residual_value", 0) > attrs["acquisition_cost"]:
            raise serializers.ValidationError({"residual_value": "Thamani ya mwisho haiwezi kuzidi bei ya kununulia."})
        # Idadi ya siku za kazi inafuata siku zilizowashwa.
        if attrs.get("active_days"):
            attrs["working_days_count"] = len(attrs["active_days"])
        elif "active_days" in attrs or "working_days_count" in attrs:
            wd = attrs.get("working_days_count", getattr(self.instance, "working_days_count", 6))
            attrs["working_days_count"] = wd
            attrs["active_days"] = list(range(min(7, wd)))
        fleet_entry = attrs.get("fleet_entry_date", getattr(self.instance, "fleet_entry_date", None))
        fleet_exit = attrs.get("fleet_exit_date", getattr(self.instance, "fleet_exit_date", None))
        if fleet_exit and not fleet_entry:
            raise serializers.ValidationError({"fleet_entry_date": "Weka kwanza tarehe gari lilipoingia kwenye biashara."})
        if fleet_entry and fleet_exit and fleet_exit <= fleet_entry:
            raise serializers.ValidationError({"fleet_exit_date": "Tarehe ya kutoka lazima iwe baada ya tarehe ya kuingia."})
        start = attrs.get("income_start", getattr(self.instance, "income_start", None))
        end = attrs.get("income_end", getattr(self.instance, "income_end", None))
        if start and end and start > end:
            raise serializers.ValidationError("Tarehe ya kuanza haiwezi kuwa baada ya tarehe ya mwisho.")
        return attrs

class ReturnSerializer(serializers.ModelSerializer):
    class Meta:
        model = Return
        fields = ["id", "vehicle", "driver_period", "driver_name_snapshot", "day", "amount", "is_excess", "confirmed_at",
                  "record_month", "week_number", "period_start", "period_end", "note"]
        read_only_fields = ["vehicle", "driver_period", "driver_name_snapshot", "confirmed_at"]

    def validate(self, data):
        week = data.get("week_number")
        month = data.get("record_month", "")
        if week is not None and not (1 <= week <= 5):
            raise serializers.ValidationError({"week_number": "Wiki iwe kati ya 1 na 5."})
        if week is not None and len(month) != 7:
            raise serializers.ValidationError({"record_month": "Chagua mwezi wa record."})
        start, end = data.get("period_start"), data.get("period_end")
        if start and end and start > end:
            raise serializers.ValidationError({"period_end": "Tarehe ya mwisho iwe baada ya ya kuanzia."})
        return data


class LostDaysSerializer(serializers.ModelSerializer):
    class Meta:
        model = LostDays
        fields = ["id", "vehicle", "month", "week_number", "days", "note"]
        read_only_fields = ["vehicle"]


class ManualLedgerEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = ManualLedgerEntry
        fields = ["id", "vehicle", "driver_period", "kind", "day", "amount", "note", "confirmed_at"]
        read_only_fields = ["vehicle", "confirmed_at"]


class PaymentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentRecord
        fields = ["id", "vehicle", "driver_period", "day", "payment_type", "amount", "note", "confirmed_at",
                  "start_date", "end_date", "is_paid"]
        read_only_fields = ["vehicle", "confirmed_at"]

    def validate(self, data):
        inst = self.instance
        start = data.get("start_date", getattr(inst, "start_date", None))
        end = data.get("end_date", getattr(inst, "end_date", None))
        ptype = data.get("payment_type", getattr(inst, "payment_type", None))
        if (start is None) != (end is None):
            raise serializers.ValidationError({"end_date": "Weka tarehe zote mbili: ya kuanza na ya kuisha."})
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Tarehe ya kuisha iwe baada ya ya kuanza."})
        if ptype == "debt_payment" and start:
            raise serializers.ValidationError({"start_date": "Malipo ya Deni hayana tarehe za kipindi."})
        return data


class ServiceRecordSerializer(serializers.ModelSerializer):
    total = serializers.IntegerField(read_only=True)

    class Meta:
        model = ServiceRecord
        fields = ["id", "vehicle", "day", "tool", "count", "unit_price", "seller", "note", "is_paid", "total"]
        read_only_fields = ["vehicle"]

    def validate_is_paid(self, value):
        if self.instance is not None and value != self.instance.is_paid:
            raise serializers.ValidationError("Hali ya malipo ya service haiwezi kubadilishwa baada ya kuhifadhiwa.")
        return value

    def validate(self, attrs):
        count = attrs.get("count", getattr(self.instance, "count", 1))
        unit_price = attrs.get("unit_price", getattr(self.instance, "unit_price", 0))
        is_paid = attrs.get("is_paid", getattr(self.instance, "is_paid", True))
        if count <= 0:
            raise serializers.ValidationError({"count": "Idadi lazima iwe zaidi ya sifuri."})
        if not is_paid and count * unit_price <= 0:
            raise serializers.ValidationError({"unit_price": "Service isiyolipwa lazima iwe na thamani zaidi ya sifuri."})
        return attrs


class TyreRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = TyreRecord
        fields = ["id", "vehicle", "day", "tyre_number", "amount", "note", "retired_on"]
        read_only_fields = ["vehicle"]


class InsuranceRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = InsuranceRecord
        fields = ["id", "vehicle", "day", "insurance_type", "amount", "months", "note"]
        read_only_fields = ["vehicle"]


class PersonalExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        from fleet.models import PersonalExpense
        model = PersonalExpense
        fields = ["id", "day", "category", "amount", "note", "makato_type", "transaction_amount"]


class TeamMemberSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=8, write_only=True)
    role = serializers.ChoiceField(choices=["manager", "driver"])
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    vehicles = serializers.ListField(child=serializers.IntegerField(), allow_empty=True, required=False)
    first_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    middle_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    identity_type = serializers.ChoiceField(choices=["nida", "licence"], required=False)
    identity_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    residence = serializers.CharField(max_length=160, required=False, allow_blank=True)
    has_family = serializers.BooleanField(required=False)
    witness_name = serializers.CharField(max_length=160, required=False, allow_blank=True)
    witness_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    witness_nida = serializers.CharField(max_length=40, required=False, allow_blank=True)
    witness_residence = serializers.CharField(max_length=160, required=False, allow_blank=True)
    manager_profile_id = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        # Personal identity and witness details belong to the Manager account only.
        if attrs.get("role") == "manager":
            if attrs.get("manager_profile_id"):
                raise serializers.ValidationError({"manager_profile_id": "Akaunti ya Manager haiunganishwi na Manager mwingine."})
            required = ("first_name", "middle_name", "last_name", "identity_type",
                        "identity_number", "residence", "has_family", "witness_name",
                        "witness_phone", "witness_nida", "witness_residence", "phone")
            missing = [field for field in required if field not in attrs or attrs[field] in ("", None)]
            if missing:
                raise serializers.ValidationError({field: "Taarifa hii inahitajika kwenye akaunti ya Manager." for field in missing})
        elif any(field in attrs for field in (
            "first_name", "middle_name", "last_name", "identity_type", "identity_number",
            "residence", "has_family", "witness_name", "witness_phone", "witness_nida", "witness_residence",
        )):
            raise serializers.ValidationError({"profile": "Taarifa binafsi hujazwa kwenye akaunti ya Manager pekee."})
        return attrs


from fleet.models import Challenge


class ChallengeSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="vehicle.name", read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Challenge
        fields = ["id", "vehicle", "vehicle_name", "title", "description", "status", "created_at",
                  "resolved_at", "created_by_name"]
        read_only_fields = ["status", "created_at", "resolved_at", "vehicle_name", "created_by_name"]

    def get_created_by_name(self, obj):
        return obj.created_by.username if obj.created_by else ""



class DowntimeEventSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="vehicle.name", read_only=True)

    class Meta:
        model = DowntimeEvent
        fields = ["id", "vehicle", "vehicle_name", "started_at", "ended_at", "category",
                  "notes", "created_by", "created_at", "updated_at"]
        read_only_fields = ["vehicle", "created_by", "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("started_at", getattr(self.instance, "started_at", None))
        end = attrs.get("ended_at", getattr(self.instance, "ended_at", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"ended_at": "Muda wa kumaliza lazima uwe baada ya muda wa kuanza."})
        return attrs


class DriverReliabilityEventSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="driver_period.vehicle.name", read_only=True)
    driver_name = serializers.CharField(source="driver_period.driver_name", read_only=True)

    class Meta:
        model = DriverReliabilityEvent
        fields = ["id", "driver_period", "vehicle_name", "driver_name", "event_date",
                  "event_type", "severity", "evidence", "status", "created_by",
                  "confirmed_by", "confirmed_at", "created_at"]
        read_only_fields = ["status", "created_by", "confirmed_by", "confirmed_at", "created_at"]

    def validate(self, attrs):
        period = attrs.get("driver_period", getattr(self.instance, "driver_period", None))
        event_date = attrs.get("event_date", getattr(self.instance, "event_date", None))
        if period and event_date and (
            event_date < period.from_date or (period.to_date and event_date > period.to_date)
        ):
            raise serializers.ValidationError({"event_date": "Tarehe ya tukio lazima iwe ndani ya kipindi cha dereva huyu."})
        if not (attrs.get("evidence", getattr(self.instance, "evidence", "")) or "").strip():
            raise serializers.ValidationError({"evidence": "Eleza ushahidi wa tukio."})
        return attrs


class KPISettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = KPISetting
        fields = ["id", "kpi_code", "target_value", "effective_from", "effective_to", "created_at"]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if start and end and end < start:
            raise serializers.ValidationError({"effective_to": "Tarehe ya mwisho haiwezi kuwa kabla ya tarehe ya kuanza."})
        return attrs


class AssetRecordSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.CharField(source="vehicle.name", read_only=True, default=None)
    book_value = serializers.SerializerMethodField()

    class Meta:
        model = AssetRecord
        fields = ["id", "vehicle", "vehicle_name", "name", "category", "asset_code",
                  "acquisition_date", "acquisition_cost", "residual_value", "useful_life_months",
                  "depreciation_method", "status", "disposed_date", "book_value", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at", "book_value"]

    def get_book_value(self, obj):
        return obj.book_value()

    def validate(self, attrs):
        instance = self.instance
        cost = attrs.get("acquisition_cost", getattr(instance, "acquisition_cost", 0))
        residual = attrs.get("residual_value", getattr(instance, "residual_value", 0))
        life = attrs.get("useful_life_months", getattr(instance, "useful_life_months", None))
        method = attrs.get("depreciation_method", getattr(instance, "depreciation_method", "straight_line"))
        category = attrs.get("category", getattr(instance, "category", "other"))
        vehicle = attrs.get("vehicle", getattr(instance, "vehicle", None))
        start = attrs.get("acquisition_date", getattr(instance, "acquisition_date", None))
        disposed = attrs.get("disposed_date", getattr(instance, "disposed_date", None))
        status = attrs.get("status", getattr(instance, "status", "active"))
        if cost <= 0:
            raise serializers.ValidationError({"acquisition_cost": "Gharama ya kununua lazima iwe zaidi ya sifuri."})
        if residual > cost:
            raise serializers.ValidationError({"residual_value": "Thamani ya mwisho haiwezi kuzidi gharama ya kununua."})
        if method == "straight_line" and (not life or life <= 0):
            raise serializers.ValidationError({"useful_life_months": "Weka muda wa matumizi kwa miezi ili kukokotoa depreciation."})
        if category == "vehicle" and not vehicle:
            raise serializers.ValidationError({"vehicle": "Unganisha mali ya aina ya Chombo na rekodi yake kwenye Vehicles ili kuepuka kuhesabu gari mara mbili."})
        if vehicle and category != "vehicle":
            raise serializers.ValidationError({"category": "Asset iliyounganishwa na chombo lazima iwe aina ya Chombo."})
        if vehicle and vehicle.owner_id != self.context["request"].user.id:
            raise serializers.ValidationError({"vehicle": "Chombo hiki si cha akaunti yako."})
        if vehicle and AssetRecord.objects.filter(vehicle=vehicle).exclude(pk=instance.pk if instance else None).exists():
            raise serializers.ValidationError({"vehicle": "Chombo hiki tayari kimeunganishwa na rekodi nyingine ya mali."})
        if start and disposed and disposed < start:
            raise serializers.ValidationError({"disposed_date": "Tarehe ya kuuza/kutoa mali haiwezi kuwa kabla ya tarehe ya kununua."})
        if status == "disposed" and not disposed:
            raise serializers.ValidationError({"disposed_date": "Weka tarehe mali ilipouzwa au kuondolewa."})
        return attrs
