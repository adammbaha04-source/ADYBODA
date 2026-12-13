"""Enterprise KPI calculations for AdyBajajI.

This module intentionally reports unavailable metrics as insufficient/not_started.
It never treats missing records as zero, and it reuses the existing report/debt engine.
"""
import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q, Sum

from fleet.models import (
    AssetRecord, DriverPeriod, FinancialPositionSnapshot, KPISetting, LostDays,
    MaintenanceSchedule, PersonalExpense, Return, ServiceRecord, TyreRecord, Vehicle,
)
from fleet.reports import build_report
from fleet.engine import in_income_window, month_weeks, months_between, resolve_week, week_span
from fleet.services import build_config
from fleet.personal_debts import DebtPayment, PersonalDebt


# Snapshot ya salio la fedha inakubaliwa ikiwa ndani ya siku hizi kabla ya tarehe ya kipimo.
CASH_SNAPSHOT_MAX_AGE_DAYS = 92

# Rejesho la kila wiki linakamilika Alhamisi ya wiki inayofuata (siku 10 baada ya Jumatatu ya wiki hiyo).
WEEKLY_DUE_OFFSET_DAYS = 10
# Rejesho la kila mwezi linakamilika siku 4 baada ya mwisho wa mwezi.
MONTHLY_DUE_OFFSET_DAYS = 4


KPI_CATALOG = [
    ("revenue_growth", "Financial Performance", "Revenue Growth", "percent", "higher",
     "Ukuaji wa makusanyo dhidi ya kipindi kilichotangulia."),
    ("operating_surplus_margin", "Financial Performance", "Operating Surplus Margin", "percent", "higher",
     "Ziada ya uendeshaji kama sehemu ya makusanyo; si faida halisi ya kihasibu."),
    ("operating_expense_ratio", "Financial Performance", "Operating Expense Ratio", "percent", "lower",
     "Gharama za biashara zilizorekodiwa kama sehemu ya makusanyo."),
    ("budget_variance", "Financial Performance", "Budget Variance", "percent", "lower_abs",
     "Tofauti ya matumizi halisi yaliyolipwa dhidi ya bajeti ya biashara."),
    ("operating_cash_flow", "Financial Performance", "Operating Cash Flow", "currency", "higher",
     "Makusanyo yaliyorekodiwa pungufu ya matumizi; malipo ya deni hayakatwi tena."),
    ("vehicle_utilization", "Fleet Performance", "Vehicle Utilization", "percent", "higher",
     "Siku za kazi zilizotumika dhidi ya siku za kazi zilizopangwa."),
    ("vehicle_availability", "Fleet Performance", "Vehicle Availability", "percent", "higher",
     "Siku za kazi zilizopangwa pungufu ya Day Loss dhidi ya siku za kazi zilizopangwa."),
    ("downtime_rate", "Fleet Performance", "Downtime Rate", "percent", "lower",
     "Day Loss dhidi ya siku za kazi zilizopangwa."),
    ("maintenance_cost_per_vehicle", "Fleet Performance", "Maintenance Cost per Vehicle", "currency", "lower",
     "Gharama za service na matairi kwa kila chombo katika kipindi."),
    ("preventive_maintenance_compliance", "Fleet Performance", "Preventive Maintenance Compliance", "percent", "higher",
     "Ratiba za preventive maintenance zilizokamilika dhidi ya zilizopaswa kukamilika."),
    ("collection_rate", "Revenue & Collection", "Collection Rate", "percent", "higher",
     "Makusanyo halisi dhidi ya lengo la makusanyo la mfumo."),
    ("revenue_per_vehicle", "Revenue & Collection", "Revenue per Vehicle", "currency", "higher",
     "Makusanyo kwa wastani wa kila chombo kilichojumuishwa kwenye ripoti."),
    ("debt_collection_efficiency", "Revenue & Collection", "Debt Collection Efficiency", "percent", "higher",
     "Malipo ya Madeni Yangu dhidi ya deni la mwanzo pamoja na madeni mapya."),
    ("outstanding_debt_ratio", "Revenue & Collection", "Outstanding Debt Ratio", "percent", "lower",
     "Salio la Madeni Yangu dhidi ya deni la mwanzo pamoja na madeni mapya."),
    ("debt_aging", "Revenue & Collection", "Debt Aging", "percent", "lower",
     "Sehemu ya madeni yanayobaki yaliyo zaidi ya siku 90 tangu yalipoingia."),
    ("driver_target_achievement", "Driver Performance", "Driver Target Achievement", "percent", "higher",
     "Makusanyo ya madereva dhidi ya malengo yao ya siku za kazi walizokuwa kwenye chombo."),
    ("driver_collection_compliance", "Driver Performance", "Driver Collection Compliance", "percent", "higher",
     "Marejesho yaliyothibitishwa dhidi ya marejesho yote yaliyorekodiwa."),
    ("late_payment_rate", "Driver Performance", "Late Payment Rate", "percent", "lower",
     "Marejesho yaliyochelewa dhidi ya yaliyofikia tarehe ya kulipa: Alhamisi ya wiki inayofuata kwa wiki, mwezi + siku 4 kwa wanaorejesha kwa mwezi."),
    ("driver_reliability", "Driver Performance", "Driver Reliability", "percent", "higher",
     "Siku za kazi za dereva zisizoathiriwa na Day Loss dhidi ya siku zake za kazi."),
    ("debt_to_asset_ratio", "Debt & Liquidity", "Debt-to-Asset Ratio", "percent", "lower",
     "Jumla ya madeni dhidi ya jumla ya mali (Asset Register pamoja na fedha taslimu)."),
    ("profit_to_debt_coverage", "Debt & Liquidity", "Profit-to-Debt Coverage", "percent", "higher",
     "Faida ya mwezi dhidi ya madeni yaliyofikia tarehe ya kulipwa mwezi huo."),
    ("return_on_assets", "Strategic Growth", "Return on Assets (ROA)", "percent", "higher",
     "Ziada ya uendeshaji ya kipindi dhidi ya wastani wa jumla ya mali. Ni proxy, si faida halisi ya kihasibu."),
    ("return_on_investment", "Strategic Growth", "Return on Investment (ROI)", "percent", "higher",
     "Faida ya kipindi (profit) dhidi ya thamani ya sokoni ya magari yote, ambayo ndiyo mtaji mkuu wa biashara."),
    ("fleet_growth_rate", "Strategic Growth", "Fleet Growth Rate", "percent", "higher",
     "Mabadiliko ya idadi ya vyombo vilivyo kwenye fleet kati ya vipindi viwili."),
]


def _month_start(month):
    year, number = map(int, month.split("-"))
    return date(year, number, 1)


def _month_end(month):
    start = _month_start(month)
    return date(start.year, start.month, calendar.monthrange(start.year, start.month)[1])


def _shift_month(month, offset):
    index = (int(month[:4]) * 12 + int(month[5:7]) - 1) + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _previous_range(start, end):
    count = (int(end[:4]) - int(start[:4])) * 12 + int(end[5:7]) - int(start[5:7]) + 1
    previous_end = _shift_month(start, -1)
    previous_start = _shift_month(previous_end, -(count - 1))
    return previous_start, previous_end


def _scheduled_dates(vehicle, start, end):
    """Configured active weekdays, respecting per-week active-day overrides."""
    cfg = build_config(vehicle)
    scheduled = set()
    first_month = f"{start.year:04d}-{start.month:02d}"
    last_month = f"{end.year:04d}-{end.month:02d}"
    for month in months_between(first_month, last_month):
        year, number = map(int, month.split("-"))
        for base_week in month_weeks(year, number, vehicle.working_days_count, vehicle.include_week5):
            week = week_span(cfg, month, base_week)
            if not in_income_window(cfg, week):
                continue
            active, _, _, _ = resolve_week(cfg, month, week.number, 0)
            day = max(start, week.start)
            last = min(end, week.end)
            while day <= last:
                if day.weekday() in active and (not cfg.income_start or day >= cfg.income_start) and (not cfg.income_end or day <= cfg.income_end):
                    scheduled.add(day)
                day += timedelta(days=1)
    return scheduled


def _scheduled_weekdays(vehicle, start, end):
    return len(_scheduled_dates(vehicle, start, end))

def _metric(code, value=None, previous=None, unit="percent", direction="higher",
            available=True, not_started=False, reason="", formula="", impact="", action=""):
    if not available:
        state = "not_started" if not_started else "insufficient"
        label = "Haijaanza" if not_started else "Taarifa hazitoshi"
        return {
            "code": code, "value": None, "previous_value": None, "change": None,
            "unit": unit, "status": state, "status_label": label,
            "target": None, "target_gap": None, "direction": direction,
            "meaning": reason, "impact": reason, "action": action or "Kamilisha taarifa zinazohitajika ndipo kipimo kianze.",
            "formula": formula, "data_status": state,
        }
    change = None if previous is None else value - previous
    return {
        "code": code, "value": round(float(value), 2), "previous_value": None if previous is None else round(float(previous), 2),
        "change": None if change is None else round(float(change), 2),
        "unit": unit, "status": "neutral", "status_label": "Lengo halijawekwa",
        "target": None, "target_gap": None, "direction": direction,
        "meaning": "", "impact": impact, "action": action,
        "formula": formula, "data_status": "available",
    }


def _value(report, key):
    return float(report.get("totals", {}).get(key) or 0)


def _surplus(report):
    t = report["totals"]
    return float(t.get("collected") or 0) - float(t.get("expenses") or 0)


def _financial_metrics(current, previous, prior, owner, start, end):
    t = current["totals"]
    p = previous["totals"]
    collected = float(t.get("collected") or 0)
    expenses = float(t.get("expenses") or 0)
    debt_paid = float(t.get("debt_payments") or 0)
    prev_collected = float(p.get("collected") or 0)
    surplus = collected - expenses
    prev_surplus = prev_collected - float(p.get("expenses") or 0)

    metrics = {}
    prior_collected = float(prior["totals"].get("collected") or 0)
    metrics["revenue_growth"] = _metric(
        "revenue_growth", ((collected - prev_collected) / prev_collected * 100) if prev_collected else None,
        ((prev_collected - prior_collected) / prior_collected * 100) if prior_collected else None,
        "percent", "higher", available=prev_collected > 0,
        reason="Kipindi kilichopita hakina makusanyo chanya ya kulinganisha.",
        formula="(Makusanyo ya sasa − makusanyo ya kipindi kilichopita) ÷ makusanyo ya kipindi kilichopita × 100."
    )
    metrics["operating_surplus_margin"] = _metric(
        "operating_surplus_margin", surplus / collected * 100 if collected else None,
        (prev_surplus / prev_collected * 100) if prev_collected else None,
        available=collected > 0, reason="Hakuna makusanyo chanya ya kugawanya ziada ya uendeshaji.",
        formula="(Makusanyo − gharama za biashara zilizorekodiwa) ÷ makusanyo × 100.",
        impact="Hupima kiasi kinachobaki baada ya gharama za biashara zilizorekodiwa; si net profit.",
        action="Kagua mabadiliko ya makusanyo na gharama za biashara."
    )
    metrics["operating_expense_ratio"] = _metric(
        "operating_expense_ratio", expenses / collected * 100 if collected else None,
        (float(p.get("expenses") or 0) / prev_collected * 100) if prev_collected else None,
        direction="lower", available=collected > 0,
        reason="Hakuna makusanyo chanya ya kupimia uwiano wa gharama.",
        formula="Gharama za biashara zilizorekodiwa ÷ makusanyo × 100.",
        action="Chunguza gharama zinazoongezeka bila kuongeza mapato."
    )

    plans = current.get("budget_plans") or []
    business_budget = sum(float(row["amount"]) for row in plans if row.get("scope") == "business")
    business_actual = sum(float(v or 0) for v in current.get("budget_actuals", {}).get("business", {}).values())
    previous_plans = previous.get("budget_plans") or []
    previous_budget = sum(float(row["amount"]) for row in previous_plans if row.get("scope") == "business")
    previous_actual = sum(float(v or 0) for v in previous.get("budget_actuals", {}).get("business", {}).values())
    metrics["budget_variance"] = _metric(
        "budget_variance",
        (business_actual - business_budget) / business_budget * 100 if business_budget else None,
        (previous_actual - previous_budget) / previous_budget * 100 if previous_budget else None,
        "percent", "lower_abs", available=business_budget > 0,
        reason="Weka bajeti ya biashara kwa kipindi husika.",
        formula="(Matumizi halisi − bajeti) ÷ bajeti × 100. Chanya = umevuka bajeti; hasi = chini ya bajeti.",
        impact="Huonyesha kwa asilimia kiasi ambacho matumizi yamezidi au kuwa chini ya bajeti.",
        action="Chunguza makundi ya matumizi yanayovuka bajeti."
    )

    # Malipo ya deni yanaweza kuwa tayari yamo kwenye expenditure; hayakatwi tena.
    ocf = collected - expenses
    prev_ocf = prev_collected - float(p.get("expenses") or 0)
    metrics["operating_cash_flow"] = _metric(
        "operating_cash_flow", ocf, prev_ocf, "currency", "higher",
        available=collected > 0 or expenses > 0,
        not_started=not (collected > 0 or expenses > 0),
        reason="Hakuna makusanyo au matumizi yaliyorekodiwa kwenye kipindi hiki.",
        formula="Makusanyo − matumizi.",
        impact="Hupima fedha inayobaki baada ya matumizi yaliyorekodiwa; malipo ya deni hayakatwi mara ya pili.",
        action="Hakikisha makusanyo na matumizi yameingizwa kwa usahihi."
    )

    def profit_to_due_debt(window_start, window_end, report):
        due_rows = PersonalDebt.objects.filter(owner=owner, due_date__range=(window_start, window_end))
        due_ids = list(due_rows.values_list("id", flat=True))
        due_balance = sum(row["balance"] for row in _debt_balances(owner, window_end)
                          if row["debt_id"] in due_ids)
        profit = float(report["totals"].get("profit") or 0)
        return profit / due_balance * 100 if due_balance > 0 else None

    coverage = profit_to_due_debt(_month_start(start), _month_end(end), current)
    coverage_prev = profit_to_due_debt(_month_start(previous["from"]), _month_end(previous["to"]), previous)
    metrics["profit_to_debt_coverage"] = _metric(
        "profit_to_debt_coverage", coverage, coverage_prev, "percent", "higher",
        available=coverage is not None,
        reason="Hakuna deni lenye tarehe ya kulipa iliyo ndani ya mwezi huu, au salio lake ni sifuri.",
        formula="Faida ya mwezi ÷ salio la madeni yanayodaiwa mwezi huo × 100.",
        impact="Huonyesha kama faida ya mwezi inaweza kufidia madeni yaliyofikia muda wa kulipwa.",
        action="Panga malipo ya madeni yanayofikia muda kwa kuzingatia faida halisi ya mwezi."
    )
    return metrics


def _fleet_metrics(current, previous, owner, start, end, vehicle_id):
    t, p = current["totals"], previous["totals"]
    vehicles = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)
    vehicle_rows = list(vehicles)
    current_vehicle_count = sum(1 for row in current.get("vehicles", []) if float(row.get("target") or 0) > 0)
    previous_vehicle_count = sum(1 for row in previous.get("vehicles", []) if float(row.get("target") or 0) > 0)
    metrics = {}

    sdate, edate = _month_start(start), _month_end(end)
    psdate, pedate = _month_start(previous["from"]), _month_end(previous["to"])

    def recorded_workdays(report, period_start, period_end):
        scheduled = {
            vehicle.id: _scheduled_dates(vehicle, period_start, period_end)
            for vehicle in vehicle_rows
        }
        denominator = sum(len(days) for days in scheduled.values())
        returns = Return.objects.filter(vehicle__in=vehicles).filter(
            Q(week_number__isnull=False, record_month__gte=report["from"], record_month__lte=report["to"])
            | Q(week_number__isnull=True, day__range=(period_start, period_end))
        )
        rows = list(returns.only("vehicle_id", "day"))
        worked = {
            (row.vehicle_id, row.day) for row in rows
            if row.day in scheduled.get(row.vehicle_id, set())
        }
        return len(worked), denominator, bool(rows)

    current_workdays, current_scheduled_days, has_current_returns = recorded_workdays(current, sdate, edate)
    previous_workdays, previous_scheduled_days, has_previous_returns = recorded_workdays(previous, psdate, pedate)
    metrics["vehicle_utilization"] = _metric(
        "vehicle_utilization",
        current_workdays / current_scheduled_days * 100 if current_scheduled_days else None,
        previous_workdays / previous_scheduled_days * 100 if previous_scheduled_days else None,
        available=current_scheduled_days > 0 and has_current_returns,
        reason="Hakuna rekodi za rejesho za kila siku za kutosha kuthibitisha siku ambazo chombo kilifanya kazi.",
        formula="Siku za kazi zenye rekodi ya rejesho ÷ siku za kazi zilizopangwa × 100."
    )
    scheduled_days_current = sum(len(_scheduled_dates(vehicle, sdate, edate)) for vehicle in vehicle_rows)
    scheduled_days_previous = sum(len(_scheduled_dates(vehicle, psdate, pedate)) for vehicle in vehicle_rows)

    def day_loss(period_start, period_end, denominator):
        first_month = f"{period_start.year:04d}-{period_start.month:02d}"
        last_month = f"{period_end.year:04d}-{period_end.month:02d}"
        rows = LostDays.objects.filter(vehicle__in=vehicles, month__gte=first_month, month__lte=last_month)
        return min(sum(row.days for row in rows), denominator)

    lost_current = day_loss(sdate, edate, scheduled_days_current)
    lost_previous = day_loss(psdate, pedate, scheduled_days_previous)
    downtime_rate = lost_current / scheduled_days_current * 100 if scheduled_days_current else None
    previous_downtime_rate = lost_previous / scheduled_days_previous * 100 if scheduled_days_previous else None
    metrics["vehicle_availability"] = _metric(
        "vehicle_availability", 100 - downtime_rate if downtime_rate is not None else None,
        100 - previous_downtime_rate if previous_downtime_rate is not None else None,
        available=scheduled_days_current > 0,
        reason="Hakuna siku za kazi zilizopangwa za kupimia availability.",
        formula="(Days of Working − Day Loss) ÷ Days of Working × 100.",
        impact="Bila Day Loss iliyorekodiwa, chombo huchukuliwa kuwa tayari kwa siku zilizopangwa."
    )
    metrics["downtime_rate"] = _metric(
        "downtime_rate", downtime_rate, previous_downtime_rate, direction="lower",
        available=scheduled_days_current > 0,
        reason="Hakuna siku za kazi zilizopangwa za kupimia Day Loss.",
        formula="Day Loss ÷ Days of Working × 100."
    )

    maintenance_cost = float(t.get("service") or 0) + float(t.get("tyres") or 0)
    prev_maintenance_cost = float(p.get("service") or 0) + float(p.get("tyres") or 0)
    maintenance_history = ServiceRecord.objects.filter(vehicle__in=vehicles).exists() or TyreRecord.objects.filter(vehicle__in=vehicles).exists()
    metrics["maintenance_cost_per_vehicle"] = _metric(
        "maintenance_cost_per_vehicle", maintenance_cost / current_vehicle_count if current_vehicle_count else None,
        prev_maintenance_cost / previous_vehicle_count if previous_vehicle_count else None, "currency", "lower",
        available=current_vehicle_count > 0 and maintenance_history, reason="Hakuna historia ya gharama za service au matairi ya kuthibitisha kipimo hiki.",
        formula="(Gharama za service + matairi) ÷ idadi ya vyombo vyenye lengo kwenye kipindi."
    )

    def preventive_compliance(period_start, period_end):
        due_end = min(period_end, date.today())
        schedules = MaintenanceSchedule.objects.filter(vehicle__in=vehicles, maintenance_type="preventive",
            scheduled_date__range=(period_start, due_end)).exclude(status="cancelled")
        due = schedules.count()
        completed = schedules.filter(status="completed", completed_date__range=(period_start, due_end)).count()
        return (completed / due * 100 if due else None)

    preventive_current = preventive_compliance(sdate, edate)
    preventive_previous = preventive_compliance(psdate, pedate)
    metrics["preventive_maintenance_compliance"] = _metric(
        "preventive_maintenance_compliance", preventive_current,
        preventive_previous, available=preventive_current is not None,
        reason="Hakuna preventive maintenance iliyopangwa na kufikia tarehe ya kutekelezwa katika kipindi hiki.",
        formula="Preventive maintenance zilizokamilika ÷ ratiba zisizofutwa zilizotakiwa × 100."
    )
    return metrics


def _collection_metrics(current, previous, prior, owner, start, end):
    t, p = current["totals"], previous["totals"]
    collected, target = float(t.get("collected") or 0), float(t.get("target") or 0)
    prev_collected, prev_target = float(p.get("collected") or 0), float(p.get("target") or 0)
    metrics = {
        "collection_rate": _metric(
            "collection_rate", collected / target * 100 if target else None,
            prev_collected / prev_target * 100 if prev_target else None,
            available=target > 0, reason="Lengo la makusanyo ni sifuri au halipo kwenye kipindi hiki.",
            formula="Makusanyo halisi ÷ lengo la mfumo × 100."
        ),
        "revenue_per_vehicle": _metric(
            "revenue_per_vehicle",
            collected / sum(1 for row in current.get("vehicles", []) if float(row.get("target") or 0) > 0) if any(float(row.get("target") or 0) > 0 for row in current.get("vehicles", [])) else None,
            prev_collected / sum(1 for row in previous.get("vehicles", []) if float(row.get("target") or 0) > 0) if any(float(row.get("target") or 0) > 0 for row in previous.get("vehicles", [])) else None,
            "currency", "higher", available=any(float(row.get("target") or 0) > 0 for row in current.get("vehicles", [])),
            reason="Hakuna chombo kilichofanya kazi katika kipindi hiki.",
            formula="Makusanyo ya kipindi ÷ idadi ya vyombo kwenye ripoti."
        ),
    }
    period_start, period_end = _month_start(start), _month_end(end)
    previous_start, previous_end = _month_start(previous["from"]), _month_end(previous["to"])

    def owner_debt_window(window_start, window_end):
        opening_rows = _debt_balances(owner, window_start - timedelta(days=1))
        ending_rows = _debt_balances(owner, window_end)
        opening = sum(row["balance"] for row in opening_rows)
        new_gross = sum(row["gross"] for row in ending_rows
                        if window_start <= row["date_incurred"] <= window_end)
        paid = DebtPayment.objects.filter(
            debt__owner=owner, paid_on__range=(window_start, window_end)
        ).aggregate(total=Sum("amount"))["total"] or 0
        closing = sum(row["balance"] for row in ending_rows)
        return opening, new_gross, float(paid), closing

    opening, new_gross, paid, closing = owner_debt_window(period_start, period_end)
    prev_opening, prev_new, prev_paid, prev_closing = owner_debt_window(previous_start, previous_end)
    debt_base = opening + new_gross
    previous_debt_base = prev_opening + prev_new
    metrics["debt_collection_efficiency"] = _metric(
        "debt_collection_efficiency", paid / debt_base * 100 if debt_base else None,
        prev_paid / previous_debt_base * 100 if previous_debt_base else None,
        available=debt_base > 0,
        reason="Hakuna deni la mwanzo au deni jipya kwenye Madeni Yangu katika kipindi hiki.",
        formula="Malipo ya Madeni Yangu ÷ (salio la deni la mwanzo + madeni mapya) × 100."
    )
    metrics["outstanding_debt_ratio"] = _metric(
        "outstanding_debt_ratio", closing / debt_base * 100 if debt_base else None,
        prev_closing / previous_debt_base * 100 if previous_debt_base else None,
        direction="lower", available=debt_base > 0,
        reason="Hakuna deni la mwanzo au deni jipya kwenye Madeni Yangu.",
        formula="Salio la Madeni Yangu mwisho wa kipindi ÷ (deni la mwanzo + madeni mapya) × 100."
    )
    return metrics


def _return_due_date(row):
    """Tarehe ya mwisho ya kulipa rejesho hili. None kama haiwezi kuamuliwa."""
    if row.week_number is None:
        if not row.record_month:
            return None
        return _month_end(row.record_month) + timedelta(days=MONTHLY_DUE_OFFSET_DAYS)
    monday = row.day - timedelta(days=row.day.weekday())
    return monday + timedelta(days=WEEKLY_DUE_OFFSET_DAYS)


def _late_payment_rate(owner, vehicle_id, period_start, period_end):
    """Asilimia ya marejesho yaliyochelewa kati ya yale ambayo tarehe yake ya kulipa imefika."""
    vehicles = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)
    today = date.today()
    returns = Return.objects.filter(vehicle__in=vehicles, day__range=(period_start, period_end)).only(
        "day", "week_number", "record_month", "confirmed_at"
    )
    due_total = 0
    late = 0
    for row in returns:
        due = _return_due_date(row)
        if due is None or due > today:
            continue
        due_total += 1
        confirmed = row.confirmed_at.date() if row.confirmed_at else None
        # Haijathibitishwa tarehe ikifika: imechelewa. Imethibitishwa baada ya tarehe: imechelewa.
        if confirmed is None or confirmed > due:
            late += 1
    return late / due_total * 100 if due_total else None


def _driver_metrics(current, previous, owner, start, end, vehicle_id):
    vehicles = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)
    vehicle_rows = list(vehicles)
    def driver_period_stats(report):
        period_start, period_end = _month_start(report["from"]), _month_end(report["to"])
        periods = list(DriverPeriod.objects.filter(vehicle__in=vehicles).filter(
            Q(to_date__isnull=True) | Q(to_date__gte=period_start)
        ).filter(from_date__lte=period_end).select_related("vehicle"))
        returns = Return.objects.filter(vehicle__in=vehicles).filter(
            Q(week_number__isnull=False, record_month__gte=report["from"], record_month__lte=report["to"])
            | Q(week_number__isnull=True, day__range=(period_start, period_end))
        )
        unlinked = returns.filter(Q(driver_period__isnull=True) | Q(driver_period__driver_name="")).count()
        returns_total = returns.count()
        returns_confirmed = returns.filter(confirmed_at__isnull=False).count()
        driver_expected = 0.0
        driver_collected = 0
        collected_by_period = {
            row["driver_period_id"]: row["v"] or 0
            for row in returns.order_by().values("driver_period_id").annotate(v=Sum("amount"))
        }
        driver_days = 0
        driver_lost_days = 0.0
        vehicle_report = {row["id"]: row for row in report.get("vehicles", [])}
        scheduled_by_vehicle = {
            vehicle.id: _scheduled_weekdays(vehicle, period_start, period_end)
            for vehicle in vehicle_rows
        }
        for period in periods:
            if not period.driver_name:
                continue
            first = max(period_start, period.from_date)
            last = min(period_end, period.to_date or period_end)
            scheduled = _scheduled_weekdays(period.vehicle, first, last)
            driver_days += scheduled
            for month in months_between(f"{first.year:04d}-{first.month:02d}", f"{last.year:04d}-{last.month:02d}"):
                month_start, month_end = _month_start(month), _month_end(month)
                overlap_start, overlap_end = max(first, month_start), min(last, month_end)
                vehicle_scheduled = _scheduled_weekdays(period.vehicle, month_start, month_end)
                driver_scheduled = _scheduled_weekdays(period.vehicle, overlap_start, overlap_end)
                lost = sum(row.days for row in LostDays.objects.filter(vehicle=period.vehicle, month=month))
                if vehicle_scheduled:
                    driver_lost_days += min(lost, vehicle_scheduled) * driver_scheduled / vehicle_scheduled
            vehicle_target = float(vehicle_report.get(period.vehicle_id, {}).get("target") or 0)
            vehicle_scheduled = scheduled_by_vehicle.get(period.vehicle_id, 0)
            if vehicle_scheduled:
                driver_expected += vehicle_target * scheduled / vehicle_scheduled
            driver_collected += collected_by_period.get(period.id, 0)

        return {
            "expected": driver_expected, "collected": driver_collected,
            "driver_days": driver_days, "driver_lost_days": min(driver_lost_days, driver_days),
            "unlinked": unlinked,
            "returns_total": returns_total, "returns_confirmed": returns_confirmed,
        }

    current_stats = driver_period_stats(current)
    previous_stats = driver_period_stats(previous)
    metrics = {}
    metrics["driver_target_achievement"] = _metric(
        "driver_target_achievement",
        current_stats["collected"] / current_stats["expected"] * 100 if current_stats["expected"] else None,
        previous_stats["collected"] / previous_stats["expected"] * 100 if previous_stats["expected"] else None,
        available=current_stats["expected"] > 0 and current_stats["unlinked"] == 0,
        reason=("Baadhi ya marejesho hayajahusishwa na historia ya dereva." if current_stats["unlinked"] else "Hakuna siku za kazi za madereva wenye malengo kwenye kipindi hiki."),
        formula="Makusanyo yaliyohusishwa na dereva ÷ lengo la chombo lililogawiwa kwa uwiano wa siku za kazi za kipindi cha dereva × 100."
    )
    metrics["driver_collection_compliance"] = _metric(
        "driver_collection_compliance",
        current_stats["returns_confirmed"] / current_stats["returns_total"] * 100 if current_stats["returns_total"] else None,
        previous_stats["returns_confirmed"] / previous_stats["returns_total"] * 100 if previous_stats["returns_total"] else None,
        available=current_stats["returns_total"] > 0,
        reason="Hakuna marejesho yaliyorekodiwa kwenye kipindi hiki.",
        formula="Marejesho yaliyothibitishwa (confirmed_at) ÷ marejesho yote yaliyorekodiwa × 100.",
        impact="Hupima kama marejesho yaliyorekodiwa yamethibitishwa na msimamizi.",
        action="Thibitisha marejesho yaliyorekodiwa ili kipimo kiwe sahihi."
    )
    metrics["driver_reliability"] = _metric(
        "driver_reliability",
        (current_stats["driver_days"] - current_stats["driver_lost_days"]) / current_stats["driver_days"] * 100 if current_stats["driver_days"] else None,
        (previous_stats["driver_days"] - previous_stats["driver_lost_days"]) / previous_stats["driver_days"] * 100 if previous_stats["driver_days"] else None,
        direction="higher", available=current_stats["driver_days"] > 0,
        reason="Hakuna siku za kazi za dereva katika kipindi hiki.",
        formula="(Siku za kazi za dereva − Day Loss inayohusishwa na kipindi chake) ÷ siku za kazi za dereva × 100.",
        impact="Hupima uwiano wa siku za kazi za dereva ambazo hazikupotea kutokana na Day Loss.",
        action="Fuatilia sababu za Day Loss na punguza siku zinazopotea."
    )
    return metrics


def _debt_balances(owner, as_of):
    """Balance of every owner debt incurred on or before as_of, as it stood on that date."""
    cutoff = as_of + timedelta(days=365)
    rows = []
    for debt in PersonalDebt.objects.filter(owner=owner, date_incurred__lte=as_of).prefetch_related("payments"):
        accrued = max((as_of - debt.accrue_from).days + 1, 0) * debt.daily_rate if debt.daily_rate and debt.accrue_from else 0
        gross = max(debt.amount + accrued + debt.adjustment, 0)
        paid = sum(payment.amount for payment in debt.payments.all() if payment.paid_on <= as_of)
        rows.append({
            "debt_id": debt.id,
            "date_incurred": debt.date_incurred,
            "gross": gross,
            "paid": min(paid, gross),
            "balance": max(gross - paid, 0),
            "age_days": (as_of - debt.date_incurred).days,
            # Deni lisilo na tarehe ya kulipa linachukuliwa kuwa la muda mfupi (linadaiwa wakati wowote).
            "current": debt.due_date is None or debt.due_date <= cutoff,
        })
    return rows


def _financial_position_kpi_inputs(owner, as_of):
    """Balance-sheet inputs using the latest cash snapshot on or before as_of, within a reasonable age."""
    snapshot = FinancialPositionSnapshot.objects.filter(
        owner=owner,
        as_of_date__lte=as_of,
        as_of_date__gte=as_of - timedelta(days=CASH_SNAPSHOT_MAX_AGE_DAYS),
    ).order_by("-as_of_date", "-id").first()
    assets = list(AssetRecord.objects.filter(
        owner=owner, acquisition_date__lte=as_of
    ))
    fixed_assets = sum(asset.book_value(as_of) for asset in assets)
    # Gari lisilo na rekodi kwenye Asset Register kabisa: register haijakamilika.
    missing_vehicles = owner.vehicles.filter(asset_record__isnull=True).count()

    rows = _debt_balances(owner, as_of)
    current_liabilities = sum(row["balance"] for row in rows if row["current"])
    non_current_liabilities = sum(row["balance"] for row in rows if not row["current"])
    total_liabilities = current_liabilities + non_current_liabilities

    cash = snapshot.cash_balance if snapshot else None
    total_assets = fixed_assets + cash if cash is not None else None
    return {
        "snapshot_date": snapshot.as_of_date if snapshot else None,
        "cash": cash, "current_assets": cash, "fixed_assets": fixed_assets,
        "total_assets": total_assets, "current_liabilities": current_liabilities,
        "non_current_liabilities": non_current_liabilities, "total_liabilities": total_liabilities,
        "missing_vehicles": missing_vehicles,
        "asset_base_complete": missing_vehicles == 0,
        "liquidity_complete": cash is not None,
    }


def _active_vehicle_count(owner, as_of):
    """Vehicles in the fleet on as_of, using the Asset Register acquisition and disposal dates."""
    registers = {asset.vehicle_id: asset for asset in AssetRecord.objects.filter(owner=owner, vehicle__isnull=False)}
    count = 0
    for vehicle in Vehicle.objects.filter(owner=owner):
        asset = registers.get(vehicle.id)
        if asset is None:
            count += 1
            continue
        disposed = asset.status == "disposed" and asset.disposed_date and asset.disposed_date <= as_of
        if asset.acquisition_date <= as_of and not disposed:
            count += 1
    return count


def _market_asset_base(owner, as_of, vehicle_id=None):
    """Vehicle market values plus cumulative recorded profit retained after recorded owner spending."""
    vehicles = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)
    market_values = list(vehicles.values_list("market_value", flat=True))
    if not market_values or any(value is None or value <= 0 for value in market_values):
        return None, None
    first_dates = [
        Return.objects.filter(vehicle__owner=owner).order_by("day").values_list("day", flat=True).first(),
        ServiceRecord.objects.filter(vehicle__owner=owner).order_by("day").values_list("day", flat=True).first(),
        TyreRecord.objects.filter(vehicle__owner=owner).order_by("day").values_list("day", flat=True).first(),
        PersonalExpense.objects.filter(owner=owner).order_by("day").values_list("day", flat=True).first(),
    ]
    first_dates = [value for value in first_dates if value and value <= as_of]
    first_month = min(first_dates).strftime("%Y-%m") if first_dates else as_of.strftime("%Y-%m")
    historical = build_report(owner, first_month, as_of.strftime("%Y-%m"), vehicle_id)
    retained_profit = float(historical["totals"].get("profit") or 0)
    vehicle_value = float(sum(market_values))
    total_assets = vehicle_value + retained_profit
    return (total_assets if total_assets > 0 else None), vehicle_value


def _position_and_strategic_kpis(owner, end, previous_end, prior_end, current, previous, prior, vehicle_id):
    cur = _financial_position_kpi_inputs(owner, end)
    prev = _financial_position_kpi_inputs(owner, previous_end)
    prior_in = _financial_position_kpi_inputs(owner, prior_end)
    result = {}

    current_assets, current_vehicle_value = _market_asset_base(owner, end, vehicle_id)
    previous_assets, previous_vehicle_value = _market_asset_base(owner, previous_end, vehicle_id)
    current_debt = sum(row["balance"] for row in _debt_balances(owner, end))
    previous_debt = sum(row["balance"] for row in _debt_balances(owner, previous_end))
    dta = current_debt / current_assets * 100 if current_assets else None
    dta_prev = previous_debt / previous_assets * 100 if previous_assets else None
    result["debt_to_asset_ratio"] = _metric(
        "debt_to_asset_ratio", dta, dta_prev, "percent", "lower",
        available=dta is not None,
        reason="Weka thamani ya sokoni kwa kila gari; mali huhesabiwa kama thamani ya magari pamoja na faida iliyokusanywa.",
        formula="Jumla ya salio la Madeni Yangu ÷ (thamani ya magari + faida iliyokusanywa) × 100.",
        impact="Huonyesha ni asilimia gani ya mali inayofunikwa na madeni yaliyobaki.",
        action="Punguza madeni au ongeza mali yenye thamani."
    )

    def current_ratio(d):
        if d["cash"] is None or d["current_liabilities"] <= 0:
            return None
        return d["cash"] / d["current_liabilities"]

    def working_capital(d):
        if d["cash"] is None:
            return None
        return d["cash"] - d["current_liabilities"]

    def capital_employed(d):
        if d["total_assets"] is None:
            return None
        return d["total_assets"] - d["current_liabilities"]

    cash_missing = cur["cash"] is None
    reason_cash = "Weka salio la fedha (Financial Position) ndani ya siku 92 kabla ya tarehe ya kipimo."

    cr, cr_prev = current_ratio(cur), current_ratio(prev)
    result["current_ratio"] = _metric(
        "current_ratio", cr, cr_prev, "ratio", "higher",
        available=cr is not None, not_started=cash_missing,
        reason=reason_cash + " Kipimo pia kinahitaji madeni yanayodaiwa ndani ya miezi 12.",
        formula="Fedha taslimu ÷ madeni yanayodaiwa ndani ya miezi 12 au yasiyo na tarehe."
    )
    wc, wc_prev = working_capital(cur), working_capital(prev)
    result["working_capital"] = _metric(
        "working_capital", wc, wc_prev, "currency", "higher",
        available=wc is not None, not_started=cash_missing,
        reason=reason_cash,
        formula="Fedha taslimu − madeni yanayodaiwa ndani ya miezi 12 au yasiyo na tarehe."
    )

    growth_ok = cur["asset_base_complete"] and prev["asset_base_complete"] and prior_in["asset_base_complete"]
    fixed_cur, fixed_prev, fixed_prior = cur["fixed_assets"], prev["fixed_assets"], prior_in["fixed_assets"]
    ag = (fixed_cur - fixed_prev) / fixed_prev * 100 if growth_ok and fixed_prev > 0 else None
    ag_prev = (fixed_prev - fixed_prior) / fixed_prior * 100 if growth_ok and fixed_prior > 0 else None
    result["asset_growth_rate"] = _metric(
        "asset_growth_rate", ag, ag_prev, "percent", "higher",
        available=ag is not None,
        reason="Asset Register haijakamilika kwa vyombo vyote, au hakuna thamani ya mali kwenye kipindi kilichotangulia.",
        formula="(Thamani ya mali mwisho wa kipindi − mwisho wa kipindi kilichotangulia) ÷ mwisho wa kipindi kilichotangulia × 100.",
        impact="Hupima kama thamani ya mali ya biashara inaongezeka au inapungua kwa kutumia book value.",
        action="Hakikisha vyombo vyote vina rekodi kwenye Asset Register."
    )

    fleet_ok = growth_ok and vehicle_id is None
    fc = _active_vehicle_count(owner, end) if fleet_ok else None
    fp = _active_vehicle_count(owner, previous_end) if fleet_ok else None
    fpr = _active_vehicle_count(owner, prior_end) if fleet_ok else None
    fg = (fc - fp) / fp * 100 if fleet_ok and fp and fp > 0 else None
    fg_prev = (fp - fpr) / fpr * 100 if fleet_ok and fpr and fpr > 0 else None
    result["fleet_growth_rate"] = _metric(
        "fleet_growth_rate", fg, fg_prev, "percent", "higher",
        available=fg is not None,
        reason="Kipimo hiki kinahitaji kuchagua fleet nzima (si chombo kimoja) na Asset Register kukamilika.",
        formula="(Idadi ya vyombo mwisho wa kipindi − kipindi kilichotangulia) ÷ kipindi kilichotangulia × 100.",
        impact="Hupima kama fleet inakua au inapungua.",
        action="Hakikisha vyombo vyote vina tarehe ya kuingia na kutolewa kwenye Asset Register."
    )

    profit_cur = _value(current, "profit")
    profit_prev = _value(previous, "profit")
    roa = profit_cur / current_assets * 100 if current_assets else None
    roa_prev = profit_prev / previous_assets * 100 if previous_assets else None
    result["return_on_assets"] = _metric(
        "return_on_assets", roa, roa_prev, "percent", "higher",
        available=roa is not None,
        reason="Thamani ya magari au faida iliyokusanywa haitoshi kuunda jumla chanya ya mali.",
        formula="Faida ya kipindi ÷ (thamani ya magari + faida iliyokusanywa) × 100.",
        impact="Hupima faida ya kipindi ikilinganishwa na mali zote zinazotumika kwenye biashara.",
        action="Kagua faida ya biashara na thamani ya mali za magari."
    )

    ce, ce_prev = capital_employed(cur), capital_employed(prev)
    roce = surplus_cur / ce * 100 if ce and ce > 0 else None
    roce_prev = surplus_prev / ce_prev * 100 if ce_prev and ce_prev > 0 else None
    result["return_on_capital_employed"] = _metric(
        "return_on_capital_employed", roce, roce_prev, "percent", "higher",
        available=roce is not None, not_started=cash_missing,
        reason=reason_cash,
        formula="Ziada ya uendeshaji ÷ (jumla ya mali − madeni ya muda mfupi) × 100.",
        impact="Proxy: hutumia ziada ya uendeshaji badala ya EBIT ya kihasibu.",
        action="Punguza madeni ya muda mfupi au ongeza mali yenye tija."
    )

    # ROI: faida ya kipindi (profit) dhidi ya mtaji mkuu, unaowakilishwa na thamani ya sokoni ya magari.
    vehicle_qs = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicle_qs = vehicle_qs.filter(pk=vehicle_id)
    market_values = [vehicle.market_value for vehicle in vehicle_qs]
    capital = sum(market_values) if market_values and all(v and v > 0 for v in market_values) else None
    roi = _value(current, "profit") / capital * 100 if capital else None
    roi_prev = _value(previous, "profit") / capital * 100 if capital else None
    result["return_on_investment"] = _metric(
        "return_on_investment", roi, roi_prev, "percent", "higher",
        available=roi is not None,
        reason="Weka thamani ya sokoni (market_value) kwa kila chombo ili kupata mtaji mkuu wa biashara.",
        formula="Faida ya kipindi (profit) ÷ thamani ya sokoni ya magari yote × 100. Kipindi kilichotangulia kinatumia mtaji ule ule.",
        impact="Hupima faida inayobaki kama asilimia ya thamani halisi ya magari yaliyo kwenye biashara.",
        action="Jaza thamani ya sokoni kwa kila gari."
    )
    return result


def _debt_kpis(owner, end, previous_end):
    current_rows = _debt_balances(owner, end)
    previous_rows = _debt_balances(owner, previous_end)

    def repayment(rows):
        gross = sum(row["gross"] for row in rows)
        paid = sum(row["paid"] for row in rows)
        return paid / gross * 100 if gross else None

    def aging(rows):
        total = sum(row["balance"] for row in rows)
        old = sum(row["balance"] for row in rows if row["age_days"] > 90)
        return old / total * 100 if total else None

    rp, rp_prev = repayment(current_rows), repayment(previous_rows)
    ag, ag_prev = aging(current_rows), aging(previous_rows)
    return {
        "debt_repayment_progress": _metric(
            "debt_repayment_progress", rp, rp_prev, "percent", "higher",
            available=rp is not None,
            reason="Hakuna deni lililoandikwa hadi tarehe ya kipimo.",
            formula="Malipo yaliyofanyika ÷ jumla ya madeni (kiasi + ushuru + marekebisho) × 100."
        ),
        "debt_aging": _metric(
            "debt_aging", ag, ag_prev, "percent", "lower",
            available=ag is not None,
            reason="Hakuna salio la deni linalobaki kwa tarehe ya kipimo.",
            formula="Salio la madeni yaliyo zaidi ya siku 90 tangu yalipoingia ÷ salio lote la madeni × 100.",
            impact="Huonyesha sehemu ya madeni iliyokaa muda mrefu bila kulipwa.",
            action="Fuatilia madeni ya zaidi ya siku 90 kwanza."
        ),
    }


def build_enterprise_kpis(owner, start, end, vehicle_id=None):
    previous_start, previous_end = _previous_range(start, end)
    prior_start, prior_end = _previous_range(previous_start, previous_end)
    current = build_report(owner, start, end, vehicle_id)
    previous = build_report(owner, previous_start, previous_end, vehicle_id)
    prior = build_report(owner, prior_start, prior_end, vehicle_id)

    metrics = {}
    metrics.update(_financial_metrics(current, previous, prior, owner, start, end))
    metrics.update(_fleet_metrics(current, previous, owner, start, end, vehicle_id))
    metrics.update(_collection_metrics(current, previous, prior, owner, start, end))
    metrics.update(_driver_metrics(current, previous, owner, start, end, vehicle_id))
    late = _late_payment_rate(owner, vehicle_id, _month_start(start), _month_end(end))
    late_prev = _late_payment_rate(owner, vehicle_id, _month_start(previous_start), _month_end(previous_end))
    metrics["late_payment_rate"] = _metric(
        "late_payment_rate", late, late_prev, "percent", "lower",
        available=late is not None,
        reason="Hakuna rejesho lililofikia tarehe ya kulipa kwenye kipindi hiki.",
        formula="Marejesho yaliyochelewa ÷ marejesho yaliyofikia tarehe ya kulipa × 100. Tarehe: Alhamisi ya wiki inayofuata kwa wiki; mwezi + siku 4 kwa wanaorejesha kwa mwezi.",
        impact="Hupima jinsi madereva wanavyokabidhi marejesho kwa wakati.",
        action="Kumbusha madereva tarehe ya mwisho ya kulipa."
    )
    metrics.update(_debt_kpis(owner, _month_end(end), _month_end(previous_end)))
    metrics.update(_position_and_strategic_kpis(
        owner, _month_end(end), _month_end(previous_end), _month_end(prior_end),
        current, previous, prior, vehicle_id,
    ))

    period_end = _month_end(end)
    for code, category, title, unit, direction, meaning in KPI_CATALOG:
        metric = metrics.get(code)
        if metric is None:
            metric = _metric(code, available=False, not_started=True, unit=unit,
                             direction=direction, reason=meaning)
        metric.update({"category": category, "title": title, "meaning": metric.get("meaning") or meaning})
        if metric["data_status"] == "available":
            period_start = _month_start(start)
            setting = KPISetting.objects.filter(
                owner=owner, kpi_code=code, effective_from__lte=period_start
            ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period_end)).order_by("-effective_from").first()
            if setting:
                target = float(setting.target_value)
                value = metric["value"]
                gap = abs(value) - target if direction == "lower_abs" else value - target
                metric["target"] = target
                metric["target_gap"] = round(gap, 2)
                metric["status"] = "good" if (abs(value) <= target if direction == "lower_abs" else (value >= target if direction == "higher" else value <= target)) else "watch" if (
                    abs(value) <= abs(target) * 1.1 if direction == "lower_abs" else (value >= target * 0.9 if direction == "higher" else value <= target * 1.1)
                ) else "poor"
                metric["status_label"] = {"good": "Lengo limefikiwa", "watch": "Karibu na lengo", "poor": "Hatua inahitajika"}[metric["status"]]
        metrics[code] = metric

    ordered = []
    for code, category, title, unit, direction, meaning in KPI_CATALOG:
        ordered.append(metrics[code])
    return {
        "from": start, "to": end, "previous_from": previous_start, "previous_to": previous_end,
        "vehicle_id": vehicle_id, "total": len(ordered), "available": sum(1 for x in ordered if x["data_status"] == "available"),
        "metrics": ordered,
        "note": "Benchmark ni kipindi kilichotangulia chenye urefu sawa. Malengo ni ya mmiliki; hakuna wastani wa sekta uliobuniwa. Karibu na lengo humaanisha matokeo yako ndani ya 10% ya lengo. Kwa Budget Variance, pengo hupimwa kwa ukubwa wa tofauti bila kujali alama ya plus/minus.",
    }
