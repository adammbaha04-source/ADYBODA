"""Enterprise KPI calculations for AdyBajajI.

This module intentionally reports unavailable metrics as insufficient/not_started.
It never treats missing records as zero, and it reuses the existing report/debt engine.
"""
import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q, Sum

from fleet.models import (
    AssetRecord, DowntimeEvent, DriverPeriod, DriverReliabilityEvent, FinancialPositionSnapshot, KPISetting,
    MaintenanceSchedule, Return, ServiceRecord, TyreRecord, Vehicle,
)
from fleet.reports import build_report
from fleet.engine import in_income_window, month_weeks, months_between, resolve_week, week_span
from fleet.services import build_config
from fleet.personal_debts import PersonalDebt


KPI_CATALOG = [
    ("revenue_growth", "Financial Performance", "Revenue Growth", "percent", "higher",
     "Ukuaji wa makusanyo dhidi ya kipindi kilichotangulia."),
    ("operating_surplus_margin", "Financial Performance", "Operating Surplus Margin", "percent", "higher",
     "Ziada ya uendeshaji kama sehemu ya makusanyo; si faida halisi ya kihasibu."),
    ("operating_expense_ratio", "Financial Performance", "Operating Expense Ratio", "percent", "lower",
     "Gharama za biashara zilizorekodiwa kama sehemu ya makusanyo."),
    ("budget_variance", "Financial Performance", "Budget Variance", "currency", "lower_abs",
     "Tofauti ya matumizi halisi yaliyolipwa dhidi ya bajeti ya biashara."),
    ("operating_cash_flow", "Financial Performance", "Operating Cash Flow", "currency", "higher",
     "Mtiririko rasmi wa fedha hauwezi kuthibitishwa bila salio la mwanzo na uainishaji kamili wa fedha."),
    ("vehicle_utilization", "Fleet Performance", "Vehicle Utilization", "percent", "higher",
     "Siku za kazi zilizotumika dhidi ya siku za kazi zilizopangwa."),
    ("vehicle_availability", "Fleet Performance", "Vehicle Availability", "percent", "higher",
     "Upatikanaji wa chombo kwa siku zilizopangwa kufanya kazi, kwa kutumia taarifa za downtime."),
    ("downtime_rate", "Fleet Performance", "Downtime Rate", "percent", "lower",
     "Siku za kazi zilizoathiriwa na downtime dhidi ya siku za kazi zilizopangwa."),
    ("maintenance_cost_per_vehicle", "Fleet Performance", "Maintenance Cost per Vehicle", "currency", "lower",
     "Gharama za service na matairi kwa kila chombo katika kipindi."),
    ("preventive_maintenance_compliance", "Fleet Performance", "Preventive Maintenance Compliance", "percent", "higher",
     "Ratiba za preventive maintenance zilizokamilika dhidi ya zilizopaswa kukamilika."),
    ("collection_rate", "Revenue & Collection", "Collection Rate", "percent", "higher",
     "Makusanyo halisi dhidi ya lengo la makusanyo la mfumo."),
    ("revenue_per_vehicle", "Revenue & Collection", "Revenue per Vehicle", "currency", "higher",
     "Makusanyo kwa wastani wa kila chombo kilichojumuishwa kwenye ripoti."),
    ("debt_collection_efficiency", "Revenue & Collection", "Debt Collection Efficiency", "percent", "higher",
     "Malipo ya deni kwenye debt engine dhidi ya deni la mwanzo pamoja na deni jipya."),
    ("outstanding_debt_ratio", "Revenue & Collection", "Outstanding Debt Ratio", "percent", "lower",
     "Deni linaloonekana kwenye debt engine dhidi ya lengo la kipindi."),
    ("debt_aging", "Revenue & Collection", "Debt Aging", "not_started", "lower",
     "Mgawanyo wa madeni ya dereva kwa umri wake bado haujahifadhiwa kihistoria."),
    ("driver_target_achievement", "Driver Performance", "Driver Target Achievement", "percent", "higher",
     "Makusanyo ya madereva dhidi ya malengo yao ya siku za kazi walizokuwa kwenye chombo."),
    ("driver_collection_compliance", "Driver Performance", "Driver Collection Compliance", "not_started", "higher",
     "Inahitaji ratiba ya makabidhiano ya kila siku na uthibitisho wa muda wa kupokea rejesho."),
    ("late_payment_rate", "Driver Performance", "Late Payment Rate", "not_started", "lower",
     "Inahitaji tarehe/muda wa rejesho lililotakiwa na muda halisi wa kupokelewa."),
    ("driver_reliability", "Driver Performance", "Driver Reliability", "percent", "lower",
     "Matukio yaliyothibitishwa kwa kila siku 100 za kazi za madereva."),
    ("driver_turnover_rate", "Driver Performance", "Driver Turnover Rate", "percent", "lower",
     "Vipindi vya madereva vilivyomalizika dhidi ya wastani wa madereva waliokuwa kazini."),
    ("debt_to_asset_ratio", "Debt & Liquidity", "Debt-to-Asset Ratio", "not_started", "lower",
     "Inahitaji Asset Register na salio la madeni ya kifedha."),
    ("current_ratio", "Debt & Liquidity", "Current Ratio", "ratio", "higher",
     "Inahitaji current assets na current liabilities."),
    ("cash_flow_coverage", "Debt & Liquidity", "Cash Flow Coverage", "not_started", "higher",
     "Inahitaji cash flow iliyothibitishwa na ratiba ya madeni."),
    ("working_capital", "Debt & Liquidity", "Working Capital", "not_started", "higher",
     "Inahitaji current assets na current liabilities."),
    ("debt_repayment_progress", "Debt & Liquidity", "Debt Repayment Progress", "not_started", "higher",
     "Inahitaji ratiba ya marejesho na salio la awali la kila deni."),
    ("return_on_assets", "Strategic Growth", "Return on Assets (ROA)", "not_started", "higher",
     "Inahitaji thamani ya assets na net operating profit inayotambulika kihasibu."),
    ("return_on_investment", "Strategic Growth", "Return on Investment (ROI)", "not_started", "higher",
     "Inahitaji mtaji uliowekezwa na faida inayohusishwa na uwekezaji."),
    ("return_on_capital_employed", "Strategic Growth", "Return on Capital Employed (ROCE)", "not_started", "higher",
     "Inahitaji EBIT, total assets na current liabilities."),
    ("asset_growth_rate", "Strategic Growth", "Asset Growth Rate", "not_started", "higher",
     "Inahitaji Asset Register yenye thamani za kihistoria."),
    ("fleet_growth_rate", "Strategic Growth", "Fleet Growth Rate", "not_started", "higher",
     "Inahitaji tarehe sahihi za kuingizwa/kutolewa kwa vyombo kwenye fleet."),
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


def _financial_metrics(current, previous, prior, owner, start, end):
    t = current["totals"]
    p = previous["totals"]
    collected = float(t.get("collected") or 0)
    expenses = float(t.get("expenses") or 0)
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
        "budget_variance", business_actual - business_budget, previous_actual - previous_budget if previous_budget > 0 else None, "currency", "lower_abs",
        available=business_budget > 0,
        reason="Weka bajeti ya biashara. Ulinganisho wa bajeti ya biashara unapatikana kwenye ripoti ya fleet nzima, si ripoti ya chombo kimoja.",
        formula="Matumizi halisi yaliyolipwa − bajeti ya biashara. Chanya = umevuka bajeti; hasi = chini ya bajeti.",
        impact="Huonyesha kama matumizi yaliyolipwa yamezidi kiwango kilichopangwa.",
        action="Weka bajeti ya biashara kwa kipindi husika na linganisha matumizi."
    )
    metrics["operating_cash_flow"] = _metric(
        "operating_cash_flow", available=False, not_started=True, unit="currency",
        reason="Taarifa za sasa hazina salio la mwanzo/mwisho na uainishaji kamili wa cash flow. Hatutaita makusanyo pungufu ya matumizi yote kuwa operating cash flow rasmi.",
        formula="Inahitaji cash receipts, operating cash payments na reconciliation ya salio.",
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
    first_tracking_event = DowntimeEvent.objects.filter(vehicle__in=vehicles).order_by("created_at").first()
    tracking_started = first_tracking_event.created_at.date() if first_tracking_event else None

    def downtime_rate_for(period_start, period_end, denominator):
        rows = list(DowntimeEvent.objects.filter(
            vehicle__in=vehicles, started_at__date__lte=period_end
        ).filter(Q(ended_at__isnull=True) | Q(ended_at__date__gte=period_start)))
        affected = set()
        for event in rows:
            first = max(period_start, event.started_at.date())
            last = min(period_end, event.ended_at.date() if event.ended_at else period_end)
            vehicle = next((v for v in vehicle_rows if v.id == event.vehicle_id), None)
            if not vehicle:
                continue
            for scheduled_day in _scheduled_dates(vehicle, first, last):
                affected.add((vehicle.id, scheduled_day))
        if tracking_started is None or period_start < tracking_started:
            return None
        return len(affected) / denominator * 100 if denominator else None

    scheduled_days_current = sum(len(_scheduled_dates(vehicle, sdate, edate)) for vehicle in vehicle_rows)
    scheduled_days_previous = sum(len(_scheduled_dates(vehicle, psdate, pedate)) for vehicle in vehicle_rows)
    downtime_rate = downtime_rate_for(sdate, edate, scheduled_days_current)
    previous_downtime_rate = downtime_rate_for(psdate, pedate, scheduled_days_previous)
    if downtime_rate is not None:
        metrics["vehicle_availability"] = _metric(
            "vehicle_availability", 100 - downtime_rate,
            100 - previous_downtime_rate if previous_downtime_rate is not None else None,
            available=scheduled_days_current > 0, reason="Hakuna siku za kazi zilizopangwa za kupimia availability.",
            formula="(Siku za kazi zilizopangwa − siku za kazi zilizoathiriwa na downtime) ÷ siku zilizopangwa × 100."
        )
        metrics["downtime_rate"] = _metric(
            "downtime_rate", downtime_rate, previous_downtime_rate, direction="lower",
            available=scheduled_days_current > 0, reason="Hakuna denominator ya siku za kazi zilizopangwa.",
            formula="Siku za kazi zilizoathiriwa na downtime ÷ siku za kazi zilizopangwa × 100."
        )
    else:
        reason = "Hakuna rekodi za downtime zilizowekwa bado; hatuwezi kudhani kuwa vyombo havikusimama."
        metrics["vehicle_availability"] = _metric("vehicle_availability", available=False, reason=reason)
        metrics["downtime_rate"] = _metric("downtime_rate", available=False, direction="lower", reason=reason)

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
    opening_debt = float(p.get("outstanding") or 0)
    new_debt = float(t.get("new_debt") or 0)
    debt_payments = float(t.get("debt_payments") or 0)
    debt_base = opening_debt + new_debt
    previous_opening_debt = float(prior["totals"].get("outstanding") or 0)
    previous_new_debt = float(p.get("new_debt") or 0)
    previous_payments = float(p.get("debt_payments") or 0)
    previous_debt_base = previous_opening_debt + previous_new_debt
    metrics["debt_collection_efficiency"] = _metric(
        "debt_collection_efficiency", debt_payments / debt_base * 100 if debt_base else None,
        previous_payments / previous_debt_base * 100 if previous_debt_base else None,
        available=debt_base > 0,
        reason="Hakuna deni la mwanzo au deni jipya la kupimia marejesho katika kipindi hiki.",
        formula="Malipo ya deni la rejesho ÷ (deni la mwanzo + deni jipya) × 100."
    )
    metrics["outstanding_debt_ratio"] = _metric(
        "outstanding_debt_ratio", float(t.get("outstanding") or 0) / target * 100 if target else None,
        float(p.get("outstanding") or 0) / prev_target * 100 if prev_target else None,
        direction="lower", available=target > 0,
        reason="Lengo la makusanyo halipo au ni sifuri.",
        formula="Deni la rejesho lililobaki mwisho wa kipindi ÷ lengo la kipindi × 100."
    )
    metrics["debt_aging"] = _metric(
        "debt_aging", available=False, not_started=True,
        reason="Debt engine huhesabu salio upya, lakini bado hatuna allocation ya kihistoria ya kila deni kwa aging buckets bila kuhifadhi historia ya madeni.",
        formula="Inahitaji umri wa kila deni lililobaki (0–30, 31–60, 61–90, zaidi ya siku 90)."
    )
    return metrics


def _driver_metrics(current, previous, owner, start, end, vehicle_id):
    vehicles = Vehicle.objects.filter(owner=owner)
    if vehicle_id:
        vehicles = vehicles.filter(pk=vehicle_id)
    vehicle_rows = list(vehicles)
    first_reliability_event = DriverReliabilityEvent.objects.filter(
        driver_period__vehicle__in=vehicles, status="confirmed"
    ).order_by("created_at").first()
    reliability_tracking_started = first_reliability_event.created_at.date() if first_reliability_event else None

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
        driver_expected = 0.0
        driver_collected = 0
        collected_by_period = {
            row["driver_period_id"]: row["v"] or 0
            for row in returns.order_by().values("driver_period_id").annotate(v=Sum("amount"))
        }
        driver_days = 0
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
            vehicle_target = float(vehicle_report.get(period.vehicle_id, {}).get("target") or 0)
            vehicle_scheduled = scheduled_by_vehicle.get(period.vehicle_id, 0)
            if vehicle_scheduled:
                driver_expected += vehicle_target * scheduled / vehicle_scheduled
            driver_collected += collected_by_period.get(period.id, 0)

        confirmed_events = DriverReliabilityEvent.objects.filter(
            driver_period__vehicle__in=vehicles,
            event_date__range=(period_start, period_end),
            status="confirmed",
        ).count()
        ended_periods = sum(
            1 for period in periods
            if period.to_date and period_start <= period.to_date <= period_end and period.driver_name
        )
        calendar_days = max(1, (period_end - period_start).days + 1)
        average_drivers = driver_days / calendar_days
        return {
            "expected": driver_expected, "collected": driver_collected,
            "driver_days": driver_days, "unlinked": unlinked,
            "confirmed_events": confirmed_events,
            "reliability_tracking_started": reliability_tracking_started,
            "turnover": ended_periods / average_drivers * 100 if average_drivers else None,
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
        "driver_collection_compliance", available=False, not_started=True,
        reason="Mfumo bado hauna ratiba ya muda wa makabidhiano na muda halisi wa kupokea rejesho kwa kila siku.",
        formula="Inahitaji handover due time na received time kwa kila siku ya kazi."
    )
    metrics["late_payment_rate"] = _metric(
        "late_payment_rate", available=False, not_started=True,
        reason="Return.day ni tarehe ya rekodi, na confirmed_at ni uthibitisho; hakuna due timestamp na received timestamp za kupima kuchelewa.",
        formula="Rejesho zilizochelewa ÷ rejesho zote zilizotakiwa × 100."
    )
    metrics["driver_reliability"] = _metric(
        "driver_reliability",
        current_stats["confirmed_events"] / current_stats["driver_days"] * 100 if current_stats["driver_days"] else None,
        previous_stats["confirmed_events"] / previous_stats["driver_days"] * 100 if previous_stats["driver_days"] else None,
        direction="lower",
        available=(current_stats["driver_days"] > 0 and current_stats["reliability_tracking_started"] is not None
                   and _month_start(start) >= current_stats["reliability_tracking_started"]),
        reason="Hakuna historia ya matukio yaliyothibitishwa ya kutosha. Rekodi sifuri haimaanishi moja kwa moja hakuna tukio.",
        formula="Matukio yaliyothibitishwa ÷ siku za kazi za madereva × 100 (matukio kwa siku 100 za kazi)."
    )
    metrics["driver_turnover_rate"] = _metric(
        "driver_turnover_rate", current_stats["turnover"], previous_stats["turnover"],
        direction="lower",
        available=current_stats["turnover"] is not None,
        reason="Historia ya mabadiliko ya madereva bado haitoshi kupima turnover; hakuna kipindi cha dereva kilichofungwa.",
        formula="Vipindi vya madereva vilivyomalizika ÷ wastani wa madereva waliokuwa kazini × 100."
    )
    return metrics


def _financial_position_kpi_inputs(owner, as_of):
    """Return conservative balance-sheet inputs; never infer missing cash or assets."""
    snapshot = FinancialPositionSnapshot.objects.filter(
        owner=owner, as_of_date=as_of
    ).order_by("-as_of_date", "-id").first()
    assets = list(AssetRecord.objects.filter(
        owner=owner, acquisition_date__lte=as_of
    ).select_related("vehicle"))
    fixed_assets = sum(asset.book_value(as_of) for asset in assets)
    registered_vehicle_ids = [asset.vehicle_id for asset in assets if asset.vehicle_id]
    missing_vehicles = owner.vehicles.exclude(id__in=registered_vehicle_ids).count()

    current = non_current = unknown = total = 0
    cutoff = as_of + timedelta(days=365)
    for debt in PersonalDebt.objects.filter(owner=owner, date_incurred__lte=as_of).prefetch_related("payments"):
        accrued = max((as_of - debt.accrue_from).days + 1, 0) * debt.daily_rate if debt.daily_rate and debt.accrue_from else 0
        gross = max(debt.amount + accrued + debt.adjustment, 0)
        paid = sum(payment.amount for payment in debt.payments.all() if payment.paid_on <= as_of)
        balance = max(gross - paid, 0)
        total += balance
        if not balance:
            continue
        if debt.due_date is None:
            unknown += balance
        elif debt.due_date <= cutoff:
            current += balance
        else:
            non_current += balance

    cash = snapshot.cash_balance if snapshot else None
    total_assets = fixed_assets + cash if cash is not None else None
    complete = bool(snapshot and missing_vehicles == 0 and unknown == 0)
    return {
        "cash": cash, "current_assets": cash, "fixed_assets": fixed_assets,
        "total_assets": total_assets, "current_liabilities": current,
        "non_current_liabilities": non_current, "unknown_liabilities": unknown,
        "total_liabilities": total, "missing_vehicles": missing_vehicles,
        "complete": complete,
        "asset_base_complete": bool(snapshot and missing_vehicles == 0),
        "liquidity_complete": complete,
    }


def _balance_sheet_kpis(owner, as_of, previous_as_of):
    current = _financial_position_kpi_inputs(owner, as_of)
    previous = _financial_position_kpi_inputs(owner, previous_as_of)

    def metric_value(data, code):
        if code == "debt_to_asset_ratio":
            if not data["asset_base_complete"] or data["total_assets"] is None:
                return None
            return data["total_liabilities"] / data["total_assets"] * 100 if data["total_assets"] > 0 else None
        if not data["liquidity_complete"] or data["total_assets"] is None:
            return None
        if code == "working_capital":
            return data["current_assets"] - data["current_liabilities"] if data["current_assets"] is not None else None
        if code == "current_ratio":
            return data["current_assets"] / data["current_liabilities"] if data["current_assets"] is not None and data["current_liabilities"] > 0 else None
        return None

    result = {}
    definitions = [
        ("debt_to_asset_ratio", "percent", "lower", "Total liabilities ÷ total assets × 100."),
        ("current_ratio", "ratio", "higher", "Current assets (cash only) ÷ current liabilities."),
        ("working_capital", "currency", "higher", "Current assets (cash only) − current liabilities."),
    ]
    for code, unit, direction, formula in definitions:
        value = metric_value(current, code)
        previous_value = metric_value(previous, code)
        result[code] = _metric(
            code, value, previous_value, unit, direction,
            available=value is not None,
            reason="Taarifa za salio la fedha, Asset Register au due date za madeni hazijakamilika; current assets kwa sasa ni cash pekee.",
            not_started=current["cash"] is None,
            formula=formula,
        )
    return result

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
    metrics.update(_balance_sheet_kpis(owner, _month_end(end), _month_end(previous_end)))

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
