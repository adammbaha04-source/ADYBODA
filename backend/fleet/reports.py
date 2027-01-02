"""Financial and vehicle reports. Every figure comes from the same records the app already uses.

Definitions:
- target: weekly target x number of weeks in the month (from the debt engine's weekly rows).
- collected: driver payments recorded as income (Return records), including excess.
- outstanding: driver receivables at the end of the period from the debt engine.
- expenses (incurred): service + tyres + insurance premiums that are not settlements + government charges and owner debts recognized when incurred.
- A paid government/insurance record linked to an existing debt payment is a settlement, not a new expense. Owner debt installments are cash paid; the underlying debt is recognized once when incurred.
- budget_actuals: cash paid in the selected period, including owner debt installments; driver debt repayments are not expenses.
- personal expenses: owner's Matumizi records (owner level, not per vehicle).
- lost target: lost days x daily target.
- profit: collected - incurred vehicle expenses - personal expenses - lost target.
"""
import calendar
import logging
from datetime import date
from django.db.models import Q, Sum
from fleet.engine import months_between, month_weeks, month_stats
from fleet.models import (Return, LostDays, ServiceRecord, TyreRecord, InsuranceRecord, PaymentRecord,
                          PersonalExpense, UserProfile, BudgetPlan)
from fleet.services import vehicle_debt, debt_summary, build_config
from fleet.personal_debts import DebtPayment, PersonalDebt

WEEK_TYPES = ("WEEKLY_DEFICIT", "WEEKLY_EXCESS", "EXCESS_PAYMENT", "NO_CHANGE")
MONTHS_SW = ["Januari", "Februari", "Machi", "Aprili", "Mei", "Juni", "Julai", "Agosti",
             "Septemba", "Oktoba", "Novemba", "Desemba"]


def _ym(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


GOV_BUDGET_CATEGORIES = {
    "TRA": "gov_tra",
    "maegesho": "gov_maegesho",
    "wrong_parking": "gov_wrong_parking",
    "police": "gov_police",
}
GOV_TYPE_TO_BUDGET = {
    "tra": "gov_tra", "maegesho": "gov_maegesho",
    "wrong_parking": "gov_wrong_parking", "police": "gov_police",
}


def build_budget_actuals(owner, start: str, end: str, vehicle_id=None):
    """Single source of truth for cash actually paid in Budget and Reports."""
    sy, sm = (int(x) for x in start.split("-"))
    ey, em = (int(x) for x in end.split("-"))
    start_date = date(sy, sm, 1)
    end_date = date(ey, em, calendar.monthrange(ey, em)[1])
    vehicles = owner.vehicles.all()
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)

    business = {
        "service": 0, "tairi": 0, "bima": 0, "gov_tra": 0,
        "gov_maegesho": 0, "gov_wrong_parking": 0, "gov_police": 0,
        "deni": 0, "mengineyo": 0,
    }
    sources = {}

    for row in ServiceRecord.objects.filter(vehicle__in=vehicles, day__range=(start_date, end_date), is_paid=True):
        business["service"] += row.count * row.unit_price
    business["tairi"] = TyreRecord.objects.filter(
        vehicle__in=vehicles, day__range=(start_date, end_date)
    ).aggregate(t=Sum("amount"))["t"] or 0
    business["bima"] = InsuranceRecord.objects.filter(
        vehicle__in=vehicles, day__range=(start_date, end_date)
    ).aggregate(t=Sum("amount"))["t"] or 0

    for payment_type, category in GOV_BUDGET_CATEGORIES.items():
        business[category] = PaymentRecord.objects.filter(
            vehicle__in=vehicles, day__range=(start_date, end_date),
            payment_type=payment_type, is_paid=True,
        ).aggregate(t=Sum("amount"))["t"] or 0

    debt_payments = DebtPayment.objects.filter(
        debt__owner=owner,
        paid_on__range=(start_date, end_date),
        payment_record__isnull=True,
        insurance_record__isnull=True,
    )
    if vehicle_id:
        debt_payments = debt_payments.filter(debt__vehicle_id=vehicle_id)
    else:
        debt_payments = debt_payments.filter(Q(debt__vehicle__in=vehicles) | Q(debt__vehicle__isnull=True))
    debt_payments = debt_payments.select_related("debt")
    for payment in debt_payments:
        debt = payment.debt
        if debt.category == "service":
            category = "service"
        elif debt.category == "serikali" and debt.gov_type in GOV_TYPE_TO_BUDGET:
            category = GOV_TYPE_TO_BUDGET[debt.gov_type]
        elif debt.category == "serikali" and debt.gov_type == "bima":
            category = "bima"
        else:
            category = "deni"
        business[category] += payment.amount
        by_source = sources.setdefault(category, {})
        by_source[payment.source] = by_source.get(payment.source, 0) + payment.amount

    personal = {code: 0 for code, _ in PersonalExpense.CATEGORIES}
    if not vehicle_id:
        for row in PersonalExpense.objects.filter(owner=owner, day__range=(start_date, end_date)).values("category").annotate(t=Sum("amount")):
            personal[row["category"]] = row["t"] or 0

    business = {key: float(value or 0) for key, value in business.items()}
    personal = {key: float(value or 0) for key, value in personal.items()}
    sources = {
        category: {source: float(amount or 0) for source, amount in rows.items()}
        for category, rows in sources.items()
    }
    return {"business": business, "personal": personal, "sources": sources}


log = logging.getLogger(__name__)


def _in_month(qs, field, m):
    y, mo = int(m[:4]), int(m[5:7])
    return qs.filter(**{f"{field}__year": y, f"{field}__month": mo})


def _owner_debt_expenses(v, m):
    """Debts incurred in this month; settlements are not counted here again."""
    y, mo = int(m[:4]), int(m[5:7])
    month_start = date(y, mo, 1)
    month_end = date(y, mo, calendar.monthrange(y, mo)[1])
    qs = PersonalDebt.objects.filter(
        owner=v.owner, vehicle=v, source_service__isnull=True,
    ).filter(
        Q(date_incurred__range=(month_start, month_end))
        | Q(
            date_incurred__lt=month_start,
            daily_rate__gt=0,
            accrue_from__lte=month_end,
        )
    )
    payment_type_for_gov = {
        "tra": "TRA", "maegesho": "maegesho",
        "wrong_parking": "wrong_parking", "police": "police",
    }
    results = []
    for debt in qs:
        if debt.category not in ("service", "fundi", "mengineyo", "serikali"):
            continue
        month_start = date(y, mo, 1)
        month_end = date(y, mo, calendar.monthrange(y, mo)[1])
        if debt.daily_rate and debt.accrue_from:
            accrual_end = min(date.today(), month_end)
            accrual_start = max(month_start, debt.accrue_from)
            days = max(0, (accrual_end - accrual_start).days + 1)
            amount = days * debt.daily_rate
            if month_start <= debt.date_incurred <= min(month_end, date.today()):
                amount += debt.amount + debt.adjustment
        else:
            amount = debt.total_amount
        if debt.category == "service":
            matched_service = any(
                row.day == debt.date_incurred
                and row.tool == debt.description
                and row.count * row.unit_price == debt.amount
                for row in ServiceRecord.objects.filter(vehicle=v, day=debt.date_incurred)
            )
            if matched_service:
                continue
        if debt.category == "serikali":
            payment_type = payment_type_for_gov.get(debt.gov_type)
            if payment_type and PaymentRecord.objects.filter(
                vehicle=v, day=debt.date_incurred, payment_type=payment_type, amount=debt.amount
            ).filter(Q(is_paid=False) | Q(is_paid=True, debt_payments__isnull=True)).exists():
                continue
            if debt.gov_type == "bima" and InsuranceRecord.objects.filter(
                vehicle=v, day=debt.date_incurred, amount=debt.amount,
                debt_payments__isnull=True,
            ).exists():
                continue
        if amount > 0:
            results.append((debt, amount))
    return results


def _unassigned_owner_debt_expenses(owner, m):
    """Owner business debts without a vehicle are included only in fleet-wide totals."""
    y, mo = int(m[:4]), int(m[5:7])
    month_start = date(y, mo, 1)
    month_end = date(y, mo, calendar.monthrange(y, mo)[1])
    qs = PersonalDebt.objects.filter(
        owner=owner, vehicle__isnull=True, source_service__isnull=True,
    ).filter(
        Q(date_incurred__range=(month_start, month_end))
        | Q(
            date_incurred__lt=month_start,
            daily_rate__gt=0,
            accrue_from__lte=month_end,
        )
    )
    results = []
    for debt in qs:
        if debt.category not in ("service", "fundi", "mengineyo", "serikali"):
            continue
        if debt.daily_rate and debt.accrue_from:
            accrual_end = min(date.today(), month_end)
            accrual_start = max(month_start, debt.accrue_from)
            days = max(0, (accrual_end - accrual_start).days + 1)
            amount = days * debt.daily_rate
            if month_start <= debt.date_incurred <= min(month_end, date.today()):
                amount += debt.amount + debt.adjustment
        else:
            amount = debt.total_amount
        if amount > 0:
            results.append((debt, amount))
    return results


def _expense_items(v, m):
    """Every expense of one vehicle in one month, one row per record, with its description."""
    items = []
    for debt, amount in _owner_debt_expenses(v, m):
        label = debt.get_category_display()
        description = " · ".join(x for x in [debt.creditor, debt.description] if x)
        items.append({"category": f"Deni ({label})", "description": description or label, "amount": amount})
    for r in _in_month(ServiceRecord.objects.filter(vehicle=v), "day", m):
        bits = [r.tool or "Service"]
        if r.count and r.count > 1:
            bits.append(f"{r.count} x {r.unit_price:,}")
        if r.seller:
            bits.append(f"muuzaji: {r.seller}")
        if r.note:
            bits.append(r.note)
        items.append({"category": "Service", "description": " · ".join(bits), "amount": r.count * r.unit_price})
    for r in _in_month(TyreRecord.objects.filter(vehicle=v), "day", m):
        items.append({"category": "Tairi", "description": r.note or "Tairi", "amount": r.amount})
    for r in _in_month(InsuranceRecord.objects.filter(vehicle=v, debt_payments__isnull=True), "day", m):
        items.append({"category": "Bima", "description": r.note or "Bima", "amount": r.amount})
    labels = dict(PaymentRecord.TYPES)
    for r in _in_month(PaymentRecord.objects.filter(vehicle=v).exclude(payment_type="debt_payment").filter(Q(is_paid=False) | Q(is_paid=True, debt_payments__isnull=True)), "day", m):
        label = labels.get(r.payment_type, r.payment_type)
        items.append({"category": label, "description": r.note or label, "amount": r.amount})
    return items


def _sorted_items(items):
    """Largest first, each with its percentage of total expenses."""
    total = sum(it["amount"] for it in items)
    out = sorted(items, key=lambda it: it["amount"], reverse=True)
    for it in out:
        it["pct"] = round(it["amount"] / total * 100, 1) if total else 0
    return out


def _returns_in_month(qs, m):
    """Income belongs to the month and week chosen on the form (record_month + week_number),
    the same rule the Income screen uses. Old records without a week use their payment date."""
    from django.db.models import Q
    y, mo = int(m[:4]), int(m[5:7])
    return qs.filter(Q(week_number__isnull=False, record_month=m) |
                     Q(week_number__isnull=True, day__year=y, day__month=mo))


def vehicle_month(v, m, entries):
    s = debt_summary(entries, m, v)
    weeks = sum(1 for e in entries if e.month == m and e.type in WEEK_TYPES)
    target = sum((e.week_target or 0) for e in entries if e.month == m and e.type in WEEK_TYPES)
    collected = _returns_in_month(Return.objects.filter(vehicle=v), m).aggregate(t=Sum("amount"))["t"] or 0
    excess = _returns_in_month(Return.objects.filter(vehicle=v, is_excess=True), m).aggregate(t=Sum("amount"))["t"] or 0
    lost_map = {(l.month, l.week_number): l.days for l in v.lost_days.all()}
    st = month_stats(build_config(v), m, lost_map)
    lost_amount = st["loss"]
    lost_days = st["theoretical_days"] - st["working_days"]
    service = sum(x.count * x.unit_price for x in _in_month(ServiceRecord.objects.filter(vehicle=v), "day", m))
    tyres = _in_month(TyreRecord.objects.filter(vehicle=v), "day", m).aggregate(t=Sum("amount"))["t"] or 0
    insurance = _in_month(InsuranceRecord.objects.filter(vehicle=v, debt_payments__isnull=True), "day", m).aggregate(t=Sum("amount"))["t"] or 0
    other_qs = PaymentRecord.objects.filter(vehicle=v).exclude(payment_type="debt_payment").filter(
        Q(is_paid=False) | Q(is_paid=True, debt_payments__isnull=True)
    )
    other_pay = _in_month(other_qs, "day", m).aggregate(t=Sum("amount"))["t"] or 0
    other_debt_expenses = sum(amount for _debt, amount in _owner_debt_expenses(v, m))
    expenses = service + tyres + insurance + other_pay + other_debt_expenses
    return {
        "target": target, "collected": collected, "excess": excess,
        "new_debt": s["debt_added"], "debt_payments": s["payments"], "outstanding": s["ending_debt"],
        "lost_days": lost_days, "lost_amount": lost_amount,
        "service": service, "tyres": tyres, "insurance": insurance, "other_payments": other_pay,
        "other_debt_expenses": other_debt_expenses,
        "expenses": expenses, "weeks_in_month": weeks,
        "theoretical_target": st["theoretical_target"], "theoretical_days": st["theoretical_days"],
        "working_days": st["working_days"],
        "expense_items": _expense_items(v, m),
    }


def weekly_income(v, m):
    """Collected income per week of one month, excluding excess. Returns ({week_no: amount}, weeks_count)."""
    y, mo = int(m[:4]), int(m[5:7])
    weeks = month_weeks(y, mo, v.working_days_count, v.include_week5)
    out = {w.number: 0 for w in weeks}
    for r in Return.objects.filter(vehicle=v, is_excess=False):
        if r.week_number is not None:
            if r.record_month == m and r.week_number in out:
                out[r.week_number] += r.amount
        else:
            for w in weeks:
                if w.start <= r.day <= w.end:
                    out[w.number] += r.amount
                    break
    return out, len(weeks)


def report_title(start: str, end: str):
    """Heading words the old app used: Monthly / Quarterly / Yearly report."""
    months = months_between(start, end)
    y, mo = int(months[0][:4]), int(months[0][5:7])
    if len(months) == 1:
        return "Monthly Report", f"{MONTHS_SW[mo - 1]} {y}"
    if len(months) == 3 and mo in (1, 4, 7, 10):
        return "Quarterly Report", f"Q{(mo - 1) // 3 + 1} {y}"
    if len(months) == 12 and mo == 1:
        return "Yearly Report", str(y)
    return "Financial Report", f"{start} to {end}"


def build_report(owner, start: str, end: str, vehicle_id=None):
    """Wraps the calculation so any error is written to the Render logs with its full traceback."""
    try:
        return _build_report(owner, start, end, vehicle_id)
    except Exception:
        log.exception("Report failed: owner=%s start=%s end=%s vehicle=%s", owner.id, start, end, vehicle_id)
        raise


def _build_report(owner, start: str, end: str, vehicle_id=None):
    vehicles = list(owner.vehicles.prefetch_related("driver_periods").all())
    if vehicle_id:
        vehicles = [v for v in vehicles if v.id == vehicle_id]
    months = months_between(start, end)
    single = len(months) == 1
    per_vehicle = []
    all_items = []
    month_rows = {m: {"target": 0, "collected": 0, "excess": 0, "new_debt": 0, "debt_payments": 0,
                      "outstanding": 0, "expenses": 0, "lost_amount": 0, "lost_days": 0,
                      "theoretical_target": 0, "theoretical_days": 0, "working_days": 0,
                      "service": 0, "tyres": 0, "insurance": 0, "other_payments": 0, "other_debt_expenses": 0} for m in months}
    for v in vehicles:
        entries = vehicle_debt(v, end)
        tot = {k: 0 for k in ("target", "collected", "excess", "lost_days", "lost_amount", "expenses",
                              "new_debt", "debt_payments", "service", "tyres", "insurance", "other_payments", "other_debt_expenses",
                              "theoretical_target", "theoretical_days", "working_days")}
        last_outstanding = 0
        week_totals = {}
        week_count = 0
        for m in months:
            r = vehicle_month(v, m, entries)
            all_items.extend({**it, "vehicle": v.name} for it in r["expense_items"])
            mr = month_rows[m]
            for k in ("target", "collected", "excess", "new_debt", "debt_payments", "lost_days", "lost_amount",
                      "expenses", "service", "tyres", "insurance", "other_payments", "other_debt_expenses",
                      "theoretical_target", "theoretical_days", "working_days"):
                mr[k] += r[k]
                tot[k] += r[k]
            mr["outstanding"] += r["outstanding"]
            last_outstanding = r["outstanding"]
            if single:
                wk, week_count = weekly_income(v, m)
                week_totals = wk
        latest = sorted(v.driver_periods.all(), key=lambda p: p.from_date)
        driver = latest[-1].driver_name if latest else ""
        weekly_target = v.daily_target * v.working_days_count
        per_vehicle.append({
            "id": v.id, "name": v.name, "type": v.vehicle_type, "driver": driver,
            "working_days": v.working_days_count, "daily_target": v.daily_target, "weekly_target": weekly_target,
            "target": tot["target"], "collected": tot["collected"], "excess": tot["excess"],
            "outstanding": last_outstanding, "new_debt": tot["new_debt"], "debt_payments": tot["debt_payments"],
            "lost_days": tot["lost_days"], "lost_amount": tot["lost_amount"],
            "service": tot["service"], "tyres": tot["tyres"], "insurance": tot["insurance"],
            "other_payments": tot["other_payments"], "other_debt_expenses": tot["other_debt_expenses"], "expenses": tot["expenses"],
            "weeks": [{"number": n, "amount": a} for n, a in sorted(week_totals.items())] if single else [],
            "week_count": week_count if single else 0,
            "profit": tot["collected"] - tot["expenses"] - tot["lost_amount"],
        })

    personal = {}
    personal_by_cat = {code: 0 for code, _ in PersonalExpense.CATEGORIES}
    for m in months:
        y, mo = int(m[:4]), int(m[5:7])
        qs = PersonalExpense.objects.filter(owner=owner, day__year=y, day__month=mo) if not vehicle_id else PersonalExpense.objects.none()
        personal[m] = qs.aggregate(t=Sum("amount"))["t"] or 0
        for row in qs.values("category").annotate(t=Sum("amount")):
            personal_by_cat[row["category"]] = personal_by_cat.get(row["category"], 0) + (row["t"] or 0)

    if vehicle_id is None:
        for m in months:
            for debt, amount in _unassigned_owner_debt_expenses(owner, m):
                month_rows[m]["other_debt_expenses"] += amount
                month_rows[m]["expenses"] += amount
                description = " · ".join(x for x in [debt.creditor, debt.description] if x)
                all_items.append({
                    "category": f"Deni ({debt.get_category_display()})",
                    "description": description or debt.get_category_display(),
                    "amount": amount, "vehicle": "Owner level",
                })
    series = [{**month_rows[m], "month": m, "profit": month_rows[m]["collected"] - month_rows[m]["expenses"] - personal[m] - month_rows[m]["lost_amount"]} for m in months]
    totals = {k: sum(r[k] for r in series) for k in
              ("target", "collected", "excess", "new_debt", "debt_payments", "expenses", "lost_days", "lost_amount",
               "service", "tyres", "insurance", "other_payments", "other_debt_expenses", "theoretical_target", "theoretical_days",
               "working_days")}
    totals["personal"] = sum(personal.values())
    totals["outstanding"] = series[-1]["outstanding"] if series else 0
    totals["profit"] = totals["collected"] - totals["expenses"] - totals["personal"] - totals["lost_amount"]
    # Deviation from system target: loss / system target (system target = target used + loss).
    system_target = totals["target"] + totals["lost_amount"]
    totals["system_target"] = system_target
    totals["loss_pct"] = round(totals["lost_amount"] / totals["theoretical_target"] * 100, 1) if totals["theoretical_target"] else 0
    totals["achieved_pct"] = round(totals["collected"] / totals["target"] * 100, 1) if totals["target"] else 0

    owner_debt_qs = PersonalDebt.objects.filter(owner=owner)
    if vehicle_id:
        owner_debt_qs = owner_debt_qs.filter(vehicle_id=vehicle_id)
    owner_debt_rows = list(owner_debt_qs)
    owner_liabilities = {
        "as_of": date.today().isoformat(),
        "total": float(sum(debt.balance for debt in owner_debt_rows)),
        "by_category": {},
    }
    for debt in owner_debt_rows:
        owner_liabilities["by_category"][debt.category] = (
            owner_liabilities["by_category"].get(debt.category, 0) + float(debt.balance)
        )

    prof = UserProfile.objects.filter(user=owner).first()
    cats = [{"code": code, "label": label, "amount": personal_by_cat.get(code, 0)}
            for code, label in PersonalExpense.CATEGORIES]
    kind, subtitle = report_title(start, end)
    return {
        "from": start, "to": end, "vehicle_id": vehicle_id, "single_month": single,
        "title": kind, "subtitle": subtitle,
        "totals": totals, "series": series, "vehicles": per_vehicle,
        "expense_items": _sorted_items(all_items),
        "personal_categories": cats,
        "budget_actuals": build_budget_actuals(owner, start, end, vehicle_id),
        "owner_liabilities": owner_liabilities,
        "budget_comparison_available": vehicle_id is None,
        "budget_plans": [{**row, "amount": float(row["amount"])} for row in BudgetPlan.objects.filter(owner=owner, month__gte=start, month__lte=end).values("month", "scope", "category", "amount")],
        "business_name": (prof.business_name if prof else "") or owner.username,
        "business_logo": (prof.business_logo if prof else ""),
        "generated": date.today().isoformat(),
    }
