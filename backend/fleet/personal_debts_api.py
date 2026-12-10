from datetime import date

from django.db import transaction
from django.db.models import Q
from rest_framework import decorators, serializers, viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from fleet.access import role_of
from fleet.gov_debts import MAEGESHO_RATE, create_maegesho_debt, create_tra_plan, set_current_debt
from fleet.models import Vehicle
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
        fields = ["id", "amount", "paid_on", "note", "source", "payment_record", "insurance_record", "created_at"]
        read_only_fields = ["id", "payment_record", "insurance_record", "created_at"]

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
            "vehicle",
            "gov_type",
            "allow_partial",
            "daily_rate",
            "accrue_from",
            "active_from",
        ]
        read_only_fields = ["id", "created_at", "daily_rate", "accrue_from", "active_from"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Kwa deni linalokua kila siku (Maegesho), kiasi kinachoonyeshwa ni cha leo.
        data["amount"] = instance.total_amount
        return data

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Kiasi lazima kiwe zaidi ya 0.")
        if self.instance is not None:
            if self.instance.source_service_id or self.instance.source_insurance_id or self.instance.daily_rate:
                raise serializers.ValidationError("Deni hili linahusishwa na rekodi nyingine. Hariri rekodi yake ya chanzo.")
            if value < self.instance.paid_total:
                raise serializers.ValidationError("Kiasi cha deni hakiwezi kuwa chini ya malipo yaliyokwisha fanyika.")
        return value

    def validate_vehicle(self, value):
        user = self.context["request"].user
        if value is not None and value.owner_id != user.id:
            raise serializers.ValidationError("Gari hili si lako.")
        return value

    def validate(self, attrs):
        vehicle = attrs.get("vehicle")
        if vehicle is not None and not attrs.get("vehicle_plate"):
            attrs["vehicle_plate"] = vehicle.name
        return attrs


class PersonalDebtViewSet(viewsets.ModelViewSet):
    serializer_class = PersonalDebtSerializer
    permission_classes = [OwnerOnly]

    def get_queryset(self):
        # Kila mtumiaji anaona madeni yake tu. Madeni ya tarehe ijayo (mfano robo ya TRA
        # isiyoisha bado) hayaonekani hadi tarehe yake ifike, isipokuwa yakiwa na malipo.
        today = date.today()
        return (
            PersonalDebt.objects.filter(owner=self.request.user)
            .filter(
                Q(active_from__isnull=True)
                | Q(active_from__lte=today)
                | Q(payments__isnull=False)
            )
            .distinct()
            .prefetch_related("payments")
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        with transaction.atomic():
            locked = PersonalDebt.objects.select_for_update().get(
                pk=serializer.instance.pk, owner=self.request.user
            )
            if "amount" in serializer.validated_data and serializer.validated_data["amount"] < locked.paid_total:
                raise serializers.ValidationError({"amount": "Kiasi hakiwezi kuwa chini ya malipo yaliyokwisha fanyika."})
            serializer.instance = locked
            serializer.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            locked = PersonalDebt.objects.select_for_update().get(
                pk=instance.pk, owner=self.request.user
            )
            if locked.payments.exists():
                raise serializers.ValidationError("Deni hili lina historia ya malipo. Haliwezi kufutwa.")
            if locked.source_service_id or locked.source_insurance_id:
                raise serializers.ValidationError("Deni hili limetokana na rekodi nyingine. Futa au rekebisha rekodi yake ya chanzo.")
            locked.delete()

    @decorators.action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        debt = self.get_object()
        payment = DebtPaymentSerializer(data=request.data)
        payment.is_valid(raise_exception=True)
        amount = payment.validated_data["amount"]

        # Lock the debt row while checking its current balance and recording payment.
        # This prevents two simultaneous partial payments from both spending the same balance.
        with transaction.atomic():
            locked_debt = (
                PersonalDebt.objects.select_for_update()
                .get(pk=debt.pk, owner=request.user)
            )
            current_balance = locked_debt.balance
            if amount > current_balance:
                return Response(
                    {"detail": f"Kiasi kikubwa kuliko deni lililobaki (TSh {current_balance:,})."},
                    status=400,
                )
            # allow_partial is a government-liability rule only. Owner service/fundi/other
            # debts remain payable in installments even if this flag is false.
            if locked_debt.category == "serikali" and not locked_debt.allow_partial and amount != current_balance:
                return Response(
                    {"detail": f"Deni hili la serikali linahitaji malipo kamili ya TSh {current_balance:,}."},
                    status=400,
                )

            payment.save(debt=locked_debt)

        # Pakia upya ili orodha ya malipo iwe ya sasa.
        fresh = self.get_queryset().get(pk=debt.pk)
        return Response(self.get_serializer(fresh).data, status=201)

    def _vehicle(self, request):
        try:
            vehicle_id = int(request.data.get("vehicle"))
        except (TypeError, ValueError):
            raise serializers.ValidationError({"vehicle": "Chagua gari."})
        vehicle = Vehicle.objects.filter(pk=vehicle_id, owner=request.user).first()
        if vehicle is None:
            raise serializers.ValidationError({"vehicle": "Gari hili si lako."})
        return vehicle

    def _created(self, debts):
        fresh = PersonalDebt.objects.filter(pk__in=[d.pk for d in debts]).prefetch_related("payments")
        return Response(
            PersonalDebtSerializer(fresh, many=True, context=self.get_serializer_context()).data,
            status=201,
        )

    @decorators.action(detail=False, methods=["post"], url_path="tra-plan")
    def tra_plan(self, request):
        """Makadirio ya TRA ya mwaka -> robo 4. Mwili: {vehicle, year, annual_amount}."""
        vehicle = self._vehicle(request)
        try:
            year = int(request.data.get("year") or date.today().year)
            annual = int(request.data.get("annual_amount"))
        except (TypeError, ValueError):
            raise serializers.ValidationError({"annual_amount": "Andika namba sahihi."})
        if not 2000 <= year <= 2100:
            raise serializers.ValidationError({"year": "Mwaka si sahihi."})
        if annual < 4:
            raise serializers.ValidationError({"annual_amount": "Kiasi lazima kiwe zaidi ya 0."})
        return self._created(create_tra_plan(vehicle, year, annual))

    @decorators.action(detail=False, methods=["post"], url_path="maegesho-start")
    def maegesho_start(self, request):
        """Anza kuhesabu ushuru wa Maegesho. Mwili: {vehicle, start_date?, daily_rate?, current_debt?}.
        current_debt (si lazima) ni deni halisi la sasa ulilolikuta."""
        vehicle = self._vehicle(request)
        try:
            start = date.fromisoformat(str(request.data.get("start_date") or date.today().isoformat()))
            rate = int(request.data.get("daily_rate") or MAEGESHO_RATE)
            raw_current = request.data.get("current_debt")
            current = None if raw_current in (None, "") else int(raw_current)
        except (TypeError, ValueError):
            raise serializers.ValidationError({"start_date": "Tarehe au kiasi si sahihi."})
        if rate <= 0:
            raise serializers.ValidationError({"daily_rate": "Kiasi lazima kiwe zaidi ya 0."})
        if current is not None and current < 0:
            raise serializers.ValidationError({"current_debt": "Deni haliwezi kuwa hasi."})
        return self._created(create_maegesho_debt(vehicle, start, rate, current))

    @decorators.action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        """Sahihisha deni la Maegesho kwa kiasi halisi ulichokiona. Mwili: {current_debt}."""
        debt = self.get_object()
        if not debt.daily_rate:
            raise serializers.ValidationError({"detail": "Deni hili halikui kila siku."})
        try:
            current = int(request.data.get("current_debt"))
        except (TypeError, ValueError):
            raise serializers.ValidationError({"current_debt": "Andika kiasi sahihi."})
        if current < 0:
            raise serializers.ValidationError({"current_debt": "Deni haliwezi kuwa hasi."})
        set_current_debt(debt, current)
        fresh = self.get_queryset().get(pk=debt.pk)
        return Response(self.get_serializer(fresh).data)

    @decorators.action(detail=False, methods=["get"])
    def summary(self, request):
        debts = list(self.get_queryset())
        open_debts = [d for d in debts if d.balance > 0]

        by_category = {}
        for d in debts:
            c = by_category.setdefault(d.category, {"total": 0, "balance": 0, "count": 0})
            c["total"] += d.total_amount
            c["balance"] += d.balance
            if d.balance > 0:
                c["count"] += 1

        return Response(
            {
                "total": sum(d.total_amount for d in debts),
                "paid": sum(d.paid_total for d in debts),
                "balance": sum(d.balance for d in debts),
                "pending_count": len(open_debts),
                "overdue_count": sum(1 for d in debts if d.is_overdue),
                "by_category": by_category,
            }
        )
