from rest_framework import serializers
from fleet.models import (Vehicle, DriverPeriod, Return, LostDays, ManualLedgerEntry,
                          PaymentRecord, ServiceRecord, TyreRecord, InsuranceRecord)


class DriverPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DriverPeriod
        fields = ["id", "driver_name", "phone", "from_date", "email", "residence",
                  "guarantor_name", "guarantor_phone", "reason"]


class VehicleSerializer(serializers.ModelSerializer):
    driver_periods = DriverPeriodSerializer(many=True, read_only=True)
    driver_account = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = ["id", "name", "vehicle_type", "daily_target", "working_days_count",
                  "include_week5", "no_carry_months", "driver_periods",
                  "active_days", "income_start", "income_end", "driver_account",
                  "debt_limit"]
        read_only_fields = ["no_carry_months"]

    def get_driver_account(self, obj):
        """Profile ya dereva aliyesajiliwa kwenye gari hili (jina, simu, picha). None kama hakuna."""
        from fleet.models import Membership, UserProfile
        m = Membership.objects.filter(role="driver", vehicles=obj).select_related("user").first()
        if m is None:
            return None
        p = UserProfile.objects.filter(user=m.user).first()
        return {
            "username": m.user.username,
            "full_name": (p.full_name if p and p.full_name else "") or m.user.first_name,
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
        # Idadi ya siku za kazi inafuata siku zilizowashwa.
        if attrs.get("active_days"):
            attrs["working_days_count"] = len(attrs["active_days"])
        elif "active_days" in attrs or "working_days_count" in attrs:
            wd = attrs.get("working_days_count", getattr(self.instance, "working_days_count", 6))
            attrs["working_days_count"] = wd
            attrs["active_days"] = list(range(min(7, wd)))
        start = attrs.get("income_start", getattr(self.instance, "income_start", None))
        end = attrs.get("income_end", getattr(self.instance, "income_end", None))
        if start and end and start > end:
            raise serializers.ValidationError("Tarehe ya kuanza haiwezi kuwa baada ya tarehe ya mwisho.")
        return attrs

class ReturnSerializer(serializers.ModelSerializer):
    class Meta:
        model = Return
        fields = ["id", "vehicle", "day", "amount", "is_excess", "confirmed_at",
                  "record_month", "week_number", "period_start", "period_end", "note"]
        read_only_fields = ["vehicle", "confirmed_at"]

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
        fields = ["id", "vehicle", "kind", "day", "amount", "note", "confirmed_at"]
        read_only_fields = ["vehicle", "confirmed_at"]


class PaymentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentRecord
        fields = ["id", "vehicle", "day", "payment_type", "amount", "note", "confirmed_at",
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
    password = serializers.CharField(min_length=6, write_only=True)
    role = serializers.ChoiceField(choices=["manager", "driver"])
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    vehicles = serializers.ListField(child=serializers.IntegerField(), allow_empty=True, required=False)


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
