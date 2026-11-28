from rest_framework import decorators, serializers, viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from fleet.access import role_of
from fleet.personal_debts import DebtPayment, PersonalDebt


class OwnerOnly(BasePermission):
    """Madeni Yangu ni ya mmiliki tu. Meneja na dereva hawaoni wala hawaandiki."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and role_of(request.user) == "owner"
        )


class DebtPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DebtPayment
        fields = ["id", "amount", "paid_on", "note", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Kiasi lazima kiwe zaidi ya 0.")
        return value


class PersonalDebtSerializer(serializers.ModelSerializer):
    payments = DebtPaymentSerializer(many=True, read_only=True)
    paid_total = serializers.IntegerField(read_only=True)
    balance = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = PersonalDebt
        fields = [
            "id",
            "creditor",
            "vehicle_plate",
            "category",
            "description",
            "amount",
            "date_incurred",
            "due_date",
            "created_at",
            "payments",
            "paid_total",
            "balance",
            "status",
            "is_overdue",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Kiasi lazima kiwe zaidi ya 0.")
        return value


class PersonalDebtViewSet(viewsets.ModelViewSet):
    serializer_class = PersonalDebtSerializer
    permission_classes = [OwnerOnly]

    def get_queryset(self):
        # Kila mtumiaji anaona madeni yake tu.
        return (
            PersonalDebt.objects.filter(owner=self.request.user)
            .prefetch_related("payments")
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @decorators.action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        debt = self.get_object()
        payment = DebtPaymentSerializer(data=request.data)
        payment.is_valid(raise_exception=True)
        amount = payment.validated_data["amount"]

        if amount > debt.balance:
            return Response(
                {"detail": f"Kiasi kikubwa kuliko deni lililobaki (TSh {debt.balance:,})."},
                status=400,
            )

        payment.save(debt=debt)
        # Pakia upya ili orodha ya malipo iwe ya sasa.
        fresh = self.get_queryset().get(pk=debt.pk)
        return Response(self.get_serializer(fresh).data, status=201)

    @decorators.action(detail=False, methods=["get"])
    def summary(self, request):
        debts = list(self.get_queryset())
        open_debts = [d for d in debts if d.balance > 0]

        by_category = {}
        for d in debts:
            c = by_category.setdefault(d.category, {"total": 0, "balance": 0, "count": 0})
            c["total"] += d.amount
            c["balance"] += d.balance
            if d.balance > 0:
                c["count"] += 1

        return Response(
            {
                "total": sum(d.amount for d in debts),
                "paid": sum(d.paid_total for d in debts),
                "balance": sum(d.balance for d in debts),
                "pending_count": len(open_debts),
                "overdue_count": sum(1 for d in debts if d.is_overdue),
                "by_category": by_category,
            }
        )
