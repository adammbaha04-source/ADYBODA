from datetime import timedelta

from django.db.models import Sum, Min
from rest_framework import viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from fleet.access import role_of
from fleet.financial_position import FinancialPositionSnapshot
from fleet.financial_position_serializers import FinancialPositionSnapshotSerializer
from fleet.models import AssetRecord, Return, PersonalExpense, ServiceRecord, TyreRecord, InsuranceRecord, PaymentRecord
from fleet.personal_debts import PersonalDebt
from fleet.reports import build_report


class FinancialPositionOwnerPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) == "owner")


class FinancialPositionSnapshotViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialPositionSnapshotSerializer
    permission_classes = [FinancialPositionOwnerPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return FinancialPositionSnapshot.objects.filter(owner=self.request.user)

    def _save_with_reconciliation(self, serializer, exclude_id=None, owner=None):
        owner = owner or self.request.user
        as_of = serializer.validated_data.get("as_of_date", getattr(serializer.instance, "as_of_date", None))
        before = _cash_balance(owner, as_of, exclude_id)
        entered = serializer.validated_data.get("cash_balance", getattr(serializer.instance, "cash_balance", 0))
        reason = serializer.validated_data.get("adjustment_reason", getattr(serializer.instance, "adjustment_reason", ""))
        spent = max(0, before - int(entered))
        matched = None
        matched_expense = None
        if spent and reason in ("asset_purchase", "construction"):
            categories = ["property"] if reason == "construction" else ["vehicle", "equipment", "other"]
            matched = AssetRecord.objects.filter(
                owner=owner, category__in=categories, acquisition_cost=spent,
                acquisition_date__lte=as_of,
            ).order_by("-acquisition_date", "-id").first()
        elif spent and reason == "personal":
            matched_expense = PersonalExpense.objects.filter(
                owner=owner, day=as_of, amount=spent,
            ).order_by("-id").first()
        serializer.save(
            **({"owner": owner} if exclude_id is None else {}),
            profit_baseline=_cumulative_profit(owner, as_of),
            adjustment_amount=spent,
            matched_asset=matched,
            matched_personal_expense=matched_expense,
        )

    def perform_create(self, serializer):
        self._save_with_reconciliation(serializer)

    def perform_update(self, serializer):
        self._save_with_reconciliation(serializer)


def _cumulative_profit(owner, as_of):
    """Profit accumulated from the earliest recorded operating month through as_of."""
    date_fields = [
        Return.objects.filter(vehicle__owner=owner).aggregate(d=Min("day"))["d"],
        PersonalExpense.objects.filter(owner=owner).aggregate(d=Min("day"))["d"],
        ServiceRecord.objects.filter(vehicle__owner=owner).aggregate(d=Min("day"))["d"],
        TyreRecord.objects.filter(vehicle__owner=owner).aggregate(d=Min("day"))["d"],
        InsuranceRecord.objects.filter(vehicle__owner=owner).aggregate(d=Min("day"))["d"],
        PaymentRecord.objects.filter(vehicle__owner=owner).aggregate(d=Min("day"))["d"],
        owner.vehicles.exclude(fleet_entry_date__isnull=True).aggregate(d=Min("fleet_entry_date"))["d"],
    ]
    starts = [value for value in date_fields if value]
    if not starts:
        return 0
    first = min(starts)
    start_month = f"{first.year:04d}-{first.month:02d}"
    end_month = f"{as_of.year:04d}-{as_of.month:02d}"
    if start_month > end_month:
        return 0
    return int(build_report(owner, start_month, end_month)["totals"]["profit"] or 0)


def _cash_balance(owner, as_of, exclude_snapshot_id=None):
    """Cash baseline before a new/manual snapshot, including only later profit and investments."""
    profit = _cumulative_profit(owner, as_of)
    snapshots = FinancialPositionSnapshot.objects.filter(owner=owner, as_of_date__lte=as_of)
    if exclude_snapshot_id:
        snapshots = snapshots.exclude(pk=exclude_snapshot_id)
    snapshot = snapshots.order_by("-as_of_date", "-id").first()
    if snapshot:
        baseline = snapshot.profit_baseline
        if baseline is None:
            baseline = _cumulative_profit(owner, snapshot.as_of_date)
        invested = owner.vehicles.filter(
            capital_source="profit", fleet_entry_date__gt=snapshot.as_of_date,
            fleet_entry_date__lte=as_of,
        ).aggregate(total=Sum("profit_invested_amount"))["total"] or 0
        return max(0, snapshot.cash_balance + profit - int(baseline or 0) - invested)
    invested = owner.vehicles.filter(
        capital_source="profit", fleet_entry_date__lte=as_of,
    ).aggregate(total=Sum("profit_invested_amount"))["total"] or 0
    return max(0, profit - invested)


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
            owner=owner, as_of_date__lte=as_of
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
        accumulated_profit = _cumulative_profit(owner, as_of)
        if snapshot:
            baseline = snapshot.profit_baseline
            if baseline is None:
                baseline = _cumulative_profit(owner, snapshot.as_of_date)
            new_profit = accumulated_profit - int(baseline or 0)
            later_investments = owner.vehicles.filter(
                capital_source="profit", fleet_entry_date__gt=snapshot.as_of_date,
                fleet_entry_date__lte=as_of,
            ).aggregate(total=Sum("profit_invested_amount"))["total"] or 0
            cash = max(0, snapshot.cash_balance + new_profit - later_investments)
        else:
            investments = owner.vehicles.filter(
                capital_source="profit", fleet_entry_date__lte=as_of,
            ).aggregate(total=Sum("profit_invested_amount"))["total"] or 0
            cash = max(0, accumulated_profit - investments)
        total_assets = fixed_assets + cash
        equity = total_assets - total_liabilities if total_assets is not None else None
        current_assets = cash
        current_ratio = round(current_assets / current, 2) if current_assets is not None and current > 0 else None
        working_capital = current_assets - current if current_assets is not None else None
        debt_to_asset = round(total_liabilities / total_assets * 100, 2) if total_assets is not None and total_assets > 0 else None

        limitations = []
        if snapshot is None:
            limitations.append("Fedha zilizopo zimekadiriwa kwa jumla ya faida iliyokusanywa, ukitoa uwekezaji wa faida uliorekodiwa.")
        if missing_vehicles:
            limitations.append(f"{missing_vehicles} chombo/vyombo havina thamani ya sasa sokoni iliyojazwa kwenye fomu ya gari.")
        if unknown_maturity:
            limitations.append("Baadhi ya madeni hayana due date; yameonyeshwa tofauti.")
        limitations.extend([
            "Madeni ya madereva hayajajumuishwa kama mali; collectibility haijathibitishwa.",
            "Current Assets zinajumuisha fedha zilizopo pekee; madeni yanayodaiwa na biashara hayajaongezwa kwa kuwa ukusanyaji wake haujathibitishwa.",
            "Working Capital na Current Ratio hutumia madeni yenye tarehe ya kulipa inayojulikana ndani ya miezi 12; madeni yasiyo na tarehe hiyo yanaonyeshwa tofauti na hayajafichwa.",
            "Operating Cash Flow haiwezi kuhesabiwa kwa salio la fedha pekee.",
        ])

        return Response({
            "as_of": as_of.isoformat(),
            "cash_balance": cash,
            "cash_snapshot_date": snapshot.as_of_date.isoformat() if snapshot else None,
            "cash_is_estimated": snapshot is None,
            "accumulated_profit": accumulated_profit,
            "profit_invested_in_assets": int(owner.vehicles.filter(
                capital_source="profit", fleet_entry_date__lte=as_of
            ).aggregate(total=Sum("profit_invested_amount"))["total"] or 0),
            "cash_adjustment_reason": snapshot.adjustment_reason if snapshot else "",
            "cash_adjustment_note": snapshot.adjustment_note if snapshot else "",
            "cash_adjustment_amount": snapshot.adjustment_amount if snapshot else 0,
            "cash_matched_asset": snapshot.matched_asset.name if snapshot and snapshot.matched_asset_id else None,
            "cash_matched_personal_expense": snapshot.matched_personal_expense_id if snapshot and snapshot.matched_personal_expense_id else None,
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
