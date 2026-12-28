from rest_framework import serializers
from fleet.financial_position import FinancialPositionSnapshot


class FinancialPositionSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialPositionSnapshot
        fields = ["id", "as_of_date", "cash_balance", "profit_baseline", "adjustment_reason", "adjustment_note", "adjustment_amount", "matched_asset", "matched_personal_expense", "note", "created_at", "updated_at"]
        read_only_fields = ["id", "profit_baseline", "adjustment_amount", "matched_asset", "matched_personal_expense", "created_at", "updated_at"]

    def validate_cash_balance(self, value):
        if value < 0:
            raise serializers.ValidationError("Salio la fedha haliwezi kuwa hasi.")
        return value

    def validate(self, attrs):
        owner = self.context["request"].user
        day = attrs.get("as_of_date", getattr(self.instance, "as_of_date", None))
        qs = FinancialPositionSnapshot.objects.filter(owner=owner, as_of_date=day)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if day and qs.exists():
            raise serializers.ValidationError({"as_of_date": "Tayari kuna salio lililorekodiwa kwa tarehe hii. Fungua rekodi iliyopo ili kulirekebisha."})
        return attrs
