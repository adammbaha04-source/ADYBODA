"""Read-only database tools for AdyBoda AI. All queries are tenant-scoped."""
import re
from decimal import Decimal
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.db.models import Sum
from fleet.models import (Challenge, ServiceRecord, Return, PaymentRecord,
                          DriverPeriod, PersonalExpense)
from fleet.ai_permissions import visible_vehicles, can_read_owner_finances
from fleet.reports import build_report
from fleet.personal_debts import DebtPayment, PersonalDebt

MAX_ROWS = 100


def _json_safe(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value
MAX_RANGE_DAYS = 366
TANZANIA_TZ = ZoneInfo("Africa/Dar_es_Salaam")


def _tanzania_today():
    return timezone.now().astimezone(TANZANIA_TZ).date()


def _parse_range(args):
    today = _tanzania_today()
    try:
        start = date.fromisoformat(args.get("date_from", today.isoformat()))
        end = date.fromisoformat(args.get("date_to", today.isoformat()))
    except (TypeError, ValueError):
        raise ValidationError("Tarehe lazima ziwe YYYY-MM-DD.")
    if end < start:
        raise ValidationError("Tarehe ya mwisho haiwezi kuwa kabla ya tarehe ya mwanzo.")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ValidationError("Kipindi kisizidi siku 366.")
    return start, end


def _group(rows, key_fn, amount_fn, key_name):
    totals = {}
    for x in rows:
        k = key_fn(x)
        totals[k] = totals.get(k, 0) + amount_fn(x)
    grand = sum(totals.values())
    return [{key_name: k, "total_tzs": v,
             "percent": round(v * 100 / grand, 1) if grand else 0}
            for k, v in sorted(totals.items(), key=lambda kv: -kv[1])]


def get_today_challenges(user, args):
    today = _tanzania_today()
    start = timezone.make_aware(datetime.combine(today, time.min), TANZANIA_TZ)
    end = start + timedelta(days=1)
    base_qs = Challenge.objects.filter(vehicle__in=visible_vehicles(user), created_at__gte=start, created_at__lt=end).select_related("vehicle", "created_by")
    total_count = base_qs.count()
    qs = base_qs[:MAX_ROWS]
    rows = [{"id": x.id, "vehicle": x.vehicle.name, "title": x.title,
             "description": x.description[:500], "status": x.status,
             "reported_by": x.created_by.username if x.created_by else "Haijulikani",
             "created_at": timezone.localtime(x.created_at, TANZANIA_TZ).isoformat()} for x in qs]
    return {"date": today.isoformat(), "count": total_count, "records_returned": len(rows), "items": rows}


def get_today_services(user, args):
    today = _tanzania_today()
    base_qs = ServiceRecord.objects.filter(vehicle__in=visible_vehicles(user), day=today).select_related("vehicle")
    total_count = base_qs.count()
    qs = base_qs[:MAX_ROWS]
    rows = [{"id": x.id, "vehicle": x.vehicle.name, "day": x.day.isoformat(),
             "item": x.tool, "quantity": x.count, "unit_price_tzs": x.unit_price,
             "total_tzs": x.count * x.unit_price, "is_paid": x.is_paid, "seller": x.seller, "note": x.note}
            for x in qs]
    return {"date": today.isoformat(), "count": total_count, "records_returned": len(rows),
            "total_tzs": sum(x["total_tzs"] for x in rows), "items": rows}


def get_services(user, args):
    start, end = _parse_range(args)
    vehicles = visible_vehicles(user)
    qs = ServiceRecord.objects.filter(vehicle__in=vehicles, day__range=(start, end)).select_related("vehicle").order_by("-day", "-id")
    all_rows = list(qs)
    service_debts = PersonalDebt.objects.filter(source_service__in=all_rows)
    debt_payments_paid = DebtPayment.objects.filter(
        debt__owner=user, debt__vehicle__in=vehicles, debt__category="service",
        paid_on__range=(start, end), payment_record__isnull=True,
        insurance_record__isnull=True,
    ).aggregate(t=Sum("amount"))["t"] or 0
    debt_balance_by_service = {
        debt.source_service_id: debt.balance for debt in service_debts
    }
    rows = [{
        "vehicle": x.vehicle.name, "day": x.day.isoformat(), "item": x.tool,
        "count": x.count, "unit_price": x.unit_price,
        "total_tzs": x.count * x.unit_price, "is_paid": x.is_paid,
        "debt_balance_tzs": debt_balance_by_service.get(x.id, 0),
        "seller": x.seller, "note": x.note,
    } for x in all_rows[:MAX_ROWS]]
    amount = lambda x: x.count * x.unit_price
    total_incurred = sum(amount(x) for x in all_rows)
    direct_paid = sum(amount(x) for x in all_rows if x.is_paid)
    total_paid = direct_paid + debt_payments_paid
    total_unpaid = sum(debt.balance for debt in service_debts)
    linked_service_ids = set(debt_balance_by_service)
    total_unpaid += sum(
        amount(x) for x in all_rows if not x.is_paid and x.id not in linked_service_ids
    )
    return _json_safe({
        "date_from": start.isoformat(), "date_to": end.isoformat(),
        "total_records": len(all_rows), "total_service_tzs": total_incurred,
        "total_paid_tzs": total_paid, "service_debt_installments_paid_tzs": debt_payments_paid,
        "total_unpaid_tzs": total_unpaid,
        "totals_by_item": _group(all_rows, lambda x: x.tool or "Service", amount, "item"),
        "totals_by_vehicle": _group(all_rows, lambda x: x.vehicle.name, amount, "vehicle"),
        "items": rows,
    })


def get_income_summary(user, args):
    start, end = _parse_range(args)
    qs = Return.objects.filter(vehicle__in=visible_vehicles(user), day__range=(start, end)).select_related("vehicle").order_by("-day", "-id")
    all_rows = list(qs)
    rows = [{"vehicle": x.vehicle.name, "day": x.day.isoformat(), "amount_tzs": x.amount,
             "is_excess": x.is_excess, "note": x.note} for x in all_rows[:MAX_ROWS]]
    amount = lambda x: x.amount
    return {"date_from": start.isoformat(), "date_to": end.isoformat(),
            "total_records": len(all_rows), "total_collected_tzs": sum(amount(x) for x in all_rows),
            "totals_by_vehicle": _group(all_rows, lambda x: x.vehicle.name, amount, "vehicle"),
            "totals_by_month": sorted(_group(all_rows, lambda x: x.day.strftime("%Y-%m"), amount, "month"), key=lambda r: r["month"]),
            "items": rows}


def get_payments_summary(user, args):
    start, end = _parse_range(args)
    qs = PaymentRecord.objects.filter(vehicle__in=visible_vehicles(user), day__range=(start, end)).select_related("vehicle").prefetch_related("debt_payments").order_by("-day", "-id")
    all_rows = list(qs)
    cash_paid = [x for x in all_rows if x.is_paid and x.payment_type != "debt_payment"]
    debt_settlements = [x for x in cash_paid if x.debt_payments.exists()]
    new_expenses_paid = [x for x in cash_paid if not x.debt_payments.exists()]
    driver_repayments = [x for x in all_rows if x.payment_type == "debt_payment" and x.is_paid]
    unpaid = [x for x in all_rows if not x.is_paid and x.payment_type != "debt_payment"]
    rows = [{
        "vehicle": x.vehicle.name, "day": x.day.isoformat(), "type": x.get_payment_type_display(),
        "amount_tzs": x.amount, "is_paid": x.is_paid,
        "is_debt_settlement": bool(x.is_paid and x.debt_payments.exists()),
        "is_driver_debt_repayment": x.payment_type == "debt_payment",
        "note": x.note,
    } for x in all_rows[:MAX_ROWS]]
    amount = lambda x: x.amount
    return {
        "date_from": start.isoformat(), "date_to": end.isoformat(), "total_records": len(all_rows),
        "total_paid_tzs": sum(amount(x) for x in cash_paid),
        "total_new_expenses_paid_tzs": sum(amount(x) for x in new_expenses_paid),
        "total_debt_settlements_tzs": sum(amount(x) for x in debt_settlements),
        "total_driver_debt_repayments_tzs": sum(amount(x) for x in driver_repayments),
        "total_unpaid_liabilities_tzs": sum(amount(x) for x in unpaid),
        "totals_by_type": _group(cash_paid, lambda x: x.get_payment_type_display(), amount, "type"),
        "totals_by_vehicle": _group(cash_paid, lambda x: x.vehicle.name, amount, "vehicle"),
        "totals_by_month": sorted(_group(cash_paid, lambda x: x.day.strftime("%Y-%m"), amount, "month"), key=lambda r: r["month"]),
        "items": rows,
    }


def get_financial_summary(user, args):
    """The same report and budget reconciliation engine used by the app screens."""
    if not can_read_owner_finances(user):
        raise PermissionDenied("Muhtasari wa fedha unaonekana kwa Owner pekee.")
    start_month = args.get("from_month")
    end_month = args.get("to_month")
    if not isinstance(start_month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", start_month):
        raise ValidationError({"from_month": "Tumia muundo YYYY-MM."})
    if not isinstance(end_month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", end_month):
        raise ValidationError({"to_month": "Tumia muundo YYYY-MM."})
    if start_month > end_month:
        raise ValidationError("Mwezi wa kuanzia lazima uwe kabla ya mwezi wa mwisho.")
    sy, sm = (int(x) for x in start_month.split("-"))
    ey, em = (int(x) for x in end_month.split("-"))
    if (ey - sy) * 12 + em - sm + 1 > 12:
        raise ValidationError("Chagua kipindi kisichozidi miezi 12.")
    vehicle_id = args.get("vehicle_id")
    if vehicle_id is not None:
        try:
            vehicle_id = int(vehicle_id)
        except (TypeError, ValueError):
            raise ValidationError({"vehicle_id": "ID ya chombo si sahihi."})
        if not user.vehicles.filter(pk=vehicle_id).exists():
            raise PermissionDenied("Huruhusiwi kuona chombo hicho.")
    report = build_report(user, start_month, end_month, vehicle_id)
    totals = report["totals"]
    owner_liabilities = report["owner_liabilities"]["total"]
    budgets = {"business": {}, "personal": {}}
    budget_rows = report["budget_plans"] if vehicle_id is None else []
    for row in budget_rows:
        budgets[row["scope"]][row["category"]] = budgets[row["scope"]].get(row["category"], 0) + row["amount"]
    return _json_safe({
        "date_from": start_month, "date_to": end_month,
        "vehicle_scope": report["vehicles"][0]["name"] if vehicle_id and report["vehicles"] else "All vehicles",
        "budget_comparison_available": report["budget_comparison_available"],
        "target_tzs": totals["target"], "collected_tzs": totals["collected"],
        "vehicle_expenses_incurred_tzs": totals["expenses"],
        "personal_expenses_tzs": totals["personal"], "lost_target_tzs": totals["lost_amount"],
        "profit_tzs": totals["profit"],
        "driver_receivables_outstanding_tzs": totals["outstanding"],
        "owner_liabilities_outstanding_tzs": owner_liabilities,
        "owner_liabilities_by_category": report["owner_liabilities"]["by_category"],
        "achieved_pct": round(totals["collected"] * 100 / totals["target"], 1) if totals["target"] else 0,
        "profit_margin_pct": round(totals["profit"] * 100 / totals["collected"], 1) if totals["collected"] else 0,
        "budget": budgets, "budget_actuals": report["budget_actuals"],
        "monthly": [
            {"month": row["month"], "target_tzs": row["target"], "collected_tzs": row["collected"],
             "expenses_incurred_tzs": row["expenses"], "profit_tzs": row["profit"],
             "achieved_pct": round(row["collected"] * 100 / row["target"], 1) if row["target"] else 0}
            for row in report["series"]
        ],
        "vehicles": report["vehicles"],
    })


def get_open_challenges(user, args):
    qs = Challenge.objects.filter(vehicle__in=visible_vehicles(user), status="open").select_related("vehicle", "created_by").order_by("-created_at")
    rows = [{"id": x.id, "vehicle": x.vehicle.name, "title": x.title,
             "description": x.description[:500], "reported_by": x.created_by.username if x.created_by else "Haijulikani",
             "created_at": timezone.localtime(x.created_at, TANZANIA_TZ).isoformat()} for x in qs[:MAX_ROWS]]
    return {"open_count": qs.count(), "items": rows}


def get_vehicle_overview(user, args):
    today = _tanzania_today()
    vehicles = visible_vehicles(user).order_by("name")
    rows = []
    for v in vehicles:
        driver = DriverPeriod.objects.filter(vehicle=v, from_date__lte=today).order_by("-from_date", "-id").first()
        rows.append({"vehicle_id": v.id, "vehicle": v.name, "type": v.vehicle_type,
                     "daily_target_tzs": v.daily_target, "working_days_per_week": v.working_days_count,
                     "current_driver": driver.driver_name if driver and driver.driver_name else "Hajapangiwa"})
    return {"vehicle_count": len(rows), "items": rows}


def get_personal_expenses(user, args):
    if not can_read_owner_finances(user):
        raise PermissionDenied("Matumizi binafsi yanaonekana kwa Owner pekee.")
    start, end = _parse_range(args)
    qs = PersonalExpense.objects.filter(owner=user, day__range=(start, end)).order_by("-day", "-id")
    all_rows = list(qs)
    total = sum(x.amount for x in all_rows)
    by_category = {}
    by_month = {}
    for x in all_rows:
        label = x.get_category_display()
        by_category[label] = by_category.get(label, 0) + x.amount
        month = x.day.strftime("%Y-%m")
        by_month[month] = by_month.get(month, 0) + x.amount
    categories = [{"category": k, "total_tzs": v,
                   "percent": round(v * 100 / total, 1) if total else 0}
                  for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])]
    months = [{"month": k, "total_tzs": by_month[k]} for k in sorted(by_month)]
    rows = [{"day": x.day.isoformat(), "category": x.get_category_display(),
             "amount_tzs": x.amount, "note": x.note} for x in all_rows[:MAX_ROWS]]
    return {"date_from": start.isoformat(), "date_to": end.isoformat(),
            "total_records": len(all_rows), "total_expenses_tzs": total,
            "totals_by_category": categories, "totals_by_month": months,
            "items": rows}


TOOL_HANDLERS = {
    "get_today_challenges": get_today_challenges,
    "get_today_services": get_today_services,
    "get_services": get_services,
    "get_income_summary": get_income_summary,
    "get_payments_summary": get_payments_summary,
    "get_financial_summary": get_financial_summary,
    "get_open_challenges": get_open_challenges,
    "get_vehicle_overview": get_vehicle_overview,
    "get_personal_expenses": get_personal_expenses,
}


def execute_tool(name, user, arguments):
    handler = TOOL_HANDLERS.get(name)
    if not handler:
        raise ValueError("Tool haijaruhusiwa.")
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments lazima ziwe object.")
    return handler(user, arguments)
