from datetime import timedelta

from django.db.models import Sum
from rest_framework import viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from fleet.access import role_of
from fleet.financial_position import FinancialPositionSnapshot
from fleet.financial_position_serializers import FinancialPositionSnapshotSerializer
from fleet.models import AssetRecord
from fleet.personal_debts import PersonalDebt


class FinancialPositionOwnerPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) == "owner")


class FinancialPositionSnapshotViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialPositionSnapshotSerializer
    permission_classes = [FinancialPositionOwnerPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return FinancialPositionSnapshot.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class FinancialPositionSummaryView(APIView):
    permission_classes = [FinancialPositionOwnerPermission]

    def get(self, request):
        from datetime import date

        raw_date = request.query_params.get("as_of")
        try:
            as_of = date.fromisoformat(raw_date) if raw_date else date.today()
        except ValueError:
            return Response({"detail": "Tarehe ya as_of iwe YYYY-MM-DD."}, status=400)

        owner = request.user
        snapshot = FinancialPositionSnapshot.objects.filter(
            owner=owner, as_of_date=as_of
        ).order_by("-as_of_date", "-id").first()

        assets = list(AssetRecord.objects.filter(
            owner=owner, acquisition_date__lte=as_of, vehicle__isnull=True
        ))
        vehicle_values = list(owner.vehicles.filter(
            market_value__gt=0
        ).values_list("market_value", flat=True))
        fixed_assets = sum(asset.book_value(as_of) for asset in assets) + sum(vehicle_values)

        debts = list(PersonalDebt.objects.filter(owner=owner, date_incurred__lte=as_of).prefetch_related("payments"))
        current = non_current = unknown_maturity = total_liabilities = 0
        current_cutoff = as_of + timedelta(days=365)
        for debt in debts:
            accrued = 0
            if debt.daily_rate and debt.accrue_from:
                days = (as_of - debt.accrue_from).days + 1
                accrued = max(days, 0) * debt.daily_rate
            gross = max(debt.amount + accrued + debt.adjustment, 0)
            paid = sum(payment.amount for payment in debt.payments.all() if payment.paid_on <= as_of)
            balance = max(gross - paid, 0)
            total_liabilities += balance
            if balance == 0:
                continue
            if debt.due_date is None:
                unknown_maturity += balance
            elif debt.due_date <= current_cutoff:
                current += balance
            else:
                non_current += balance

        missing_vehicles = owner.vehicles.count() - owner.vehicles.filter(market_value__gt=0).count()
        cash = snapshot.cash_balance if snapshot else None
        total_assets = fixed_assets + cash if cash is not None else None
        equity = total_assets - total_liabilities if total_assets is not None else None
        current_assets = cash
        current_ratio = round(current_assets / current, 2) if current_assets is not None and current > 0 and unknown_maturity == 0 else None
        working_capital = current_assets - current if current_assets is not None and unknown_maturity == 0 else None
        debt_to_asset = round(total_liabilities / total_assets * 100, 2) if total_assets is not None and total_assets > 0 else None

        limitations = []
        if snapshot is None:
            limitations.append("Hakuna rekodi ya salio la fedha kufikia tarehe hii.")
        if missing_vehicles:
            limitations.append(f"{missing_vehicles} chombo/vyombo havina thamani ya sasa sokoni iliyojazwa kwenye fomu ya gari.")
        if unknown_maturity:
            limitations.append("Baadhi ya madeni hayana due date; yameonyeshwa tofauti.")
        limitations.extend([
            "Madeni ya madereva hayajajumuishwa kama mali; collectibility haijathibitishwa.",
            "Current assets kwa sasa ni cash pekee; receivables nyingine hazijathibitishwa.",
            "Operating Cash Flow haiwezi kuhesabiwa kwa salio la fedha pekee.",
        ])

        return Response({
            "as_of": as_of.isoformat(),
            "cash_balance": cash,
            "cash_snapshot_date": snapshot.as_of_date.isoformat() if snapshot else None,
            "fixed_assets_book_value": fixed_assets,
            "total_assets": total_assets,
            "current_assets": current_assets,
            "current_liabilities": current,
            "non_current_liabilities": non_current,
            "unknown_maturity_liabilities": unknown_maturity,
            "total_liabilities": total_liabilities,
            "owner_equity": equity,
            "current_ratio": current_ratio,
            "working_capital": working_capital,
            "debt_to_asset_ratio": debt_to_asset,
            "asset_register_complete": missing_vehicles == 0,
            "vehicles_missing_asset_register": missing_vehicles,
            "status": "complete" if snapshot and missing_vehicles == 0 and unknown_maturity == 0 else "incomplete",
            "limitations": limitations,
        })
