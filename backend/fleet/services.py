from fleet.engine import DriverPeriod, VehicleConfig, WeekOverride, plan_month
"""Glue between Django models and the pure debt engine."""
from datetime import date, timedelta

from fleet.engine import (VehicleConfig, DriverPeriod, ReturnRecord, DebtEntry,
                          generate_entries, rebuild_chain, month_weeks, week_span)


def _month_of(d) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _government_debts(vehicle, end_month: str):
    """Malipo ya serikali (TRA, maegesho, faini) yenye start date na end date.
    Kama hayajalipwa na end date imepita, kiasi chote kinakuwa deni kuanzia siku inayofuata.
    Deni linahesabiwa kila mara, halihifadhiwi."""
    today = date.today()
    out = []
    for p in vehicle.payment_records.exclude(payment_type="debt_payment"):
        if p.is_paid or not p.start_date or not p.end_date:
            continue
        if p.end_date >= today:
            continue
        due = p.end_date + timedelta(days=1)
        month = _month_of(due)
        if month > end_month:
            continue
        label = p.get_payment_type_display()
        notes = (f"Deni la serikali: {label} ({p.start_date.strftime('%d/%m/%Y')} - "
                 f"{p.end_date.strftime('%d/%m/%Y')})")
        if p.note:
            notes += f" - {p.note}"
        out.append(DebtEntry(month=month, day=due, type="GOV_DEBT", new_debt=p.amount, notes=notes, sub=0))
    return out


def vehicle_debt(vehicle, end_month: str):
    """Full debt chain up to end_month. Nothing is stored as history;
    it is always derived from current returns, lost days, driver periods and carry-over."""
    cfg = build_config(vehicle)
    returns = [ReturnRecord(r.day, r.amount, r.is_excess, r.record_month, r.week_number,
                            r.confirmed_at is not None) for r in vehicle.returns.all()]
    lost = {(l.month, l.week_number): l.days for l in vehicle.lost_days.all()}
    manual = list(vehicle.manual_entries.all())
    # Only "Malipo ya Deni" payments reduce debt. TRA, parking and fines are expenses only,
    # unless they have a period, are unpaid and the end date has passed (then they become debt).
    debt_payments = list(vehicle.payment_records.filter(payment_type="debt_payment"))

    earliest = [(r.record_month or _month_of(r.day)) for r in vehicle.returns.all()] + \
               [_month_of(m.day) for m in manual] + \
               [_month_of(p.day) for p in debt_payments] + [end_month]
    entries = generate_entries(cfg, returns, lost, min(earliest), end_month)

    for m in manual:
        period = m.driver_period
        if period and not (period.from_date <= m.day and (period.to_date is None or m.day <= period.to_date)):
            continue  # Malipo/deni la kipindi cha zamani hubaki kwenye salio la dereva huyo, si la anayefuata.
        base = dict(month=_month_of(m.day), day=m.day, notes=m.note)
        if m.kind == "MANUAL_PAYMENT":
            entries.append(DebtEntry(type="MANUAL_PAYMENT", paid_debt=m.amount, **base))
        else:  # MANUAL_DEBT or CARRY_OVER add to the balance
            entries.append(DebtEntry(type=m.kind, new_debt=m.amount, **base))
    for p in debt_payments:
        period = p.driver_period
        if period and not (period.from_date <= p.day and (period.to_date is None or p.day <= period.to_date)):
            continue  # Malipo ya dereva wa zamani hayapunguzi deni la dereva wa sasa.
        entries.append(DebtEntry(month=_month_of(p.day), day=p.day, type="MANUAL_PAYMENT",
                                 paid_debt=p.amount, notes=p.note or "Malipo ya Deni", sub=0))
    entries.extend(_government_debts(vehicle, end_month))
    return rebuild_chain(entries, carry_over=0)


def debt_summary(entries, month: str, vehicle) -> dict:
    in_month = [e for e in entries if e.month == month]
    prior = [e for e in entries if e.month < month]
    starting = in_month[0].previous_debt if in_month else (prior[-1].remaining_debt if prior else 0)
    ending = in_month[-1].remaining_debt if in_month else starting
    return {
        "month": month,
        "starting_debt": starting,
        "debt_added": sum(e.new_debt for e in in_month),
        "payments": sum(e.paid_debt for e in in_month),
        "closed_debt": sum(e.closed_debt for e in in_month),
        "ending_debt": ending,
        "weekly_target": vehicle.daily_target * vehicle.working_days_count,
        "carry_over_on": month not in vehicle.no_carry_months,
    }


def serialize_entries(entries):
    return [{
        "id": f"{e.type}-{e.month}-{e.day.isoformat()}-{e.week_number or ''}",
        "month": e.month, "date": e.day.isoformat(), "type": e.type, "notes": e.notes,
        "previous_debt": e.previous_debt, "new_debt": e.new_debt, "paid_debt": e.paid_debt,
        "closed_debt": e.closed_debt, "remaining_debt": e.remaining_debt,
        "week_number": e.week_number, "confirmed": e.confirmed,
        "period_end": e.period_end.isoformat() if e.period_end else None,
        "week_days": e.week_days,
        "week_loss": e.week_loss,
        "driver_period_id": e.driver_period_id,
    } for e in entries]


def driver_period_balances(vehicle, end_month: str):
    """Rebuild each driver's independent debt chain; handovers never transfer balances."""
    cfg = build_config(vehicle)
    returns = list(vehicle.returns.all())
    manual = list(vehicle.manual_entries.all())
    payments = list(vehicle.payment_records.filter(payment_type="debt_payment"))
    months = [r.record_month or _month_of(r.day) for r in returns]
    months += [_month_of(x.day) for x in manual] + [_month_of(x.day) for x in payments] + [end_month]
    start_month = min(months)
    return_records = [ReturnRecord(r.day, r.amount, r.is_excess, r.record_month, r.week_number,
                                   r.confirmed_at is not None) for r in returns]
    lost = {(x.month, x.week_number): x.days for x in vehicle.lost_days.all()}
    weekly = generate_entries(cfg, return_records, lost, start_month, end_month)
    result = {}
    for period in vehicle.driver_periods.all():
        entries = [e for e in weekly if e.driver_period_id == period.id]
        # Mwezi usio na carry-over hufunga salio la kila dereva aliyekuwa na wiki ya kazi,
        # si dereva aliyekuwa kwenye bajaji wiki ya mwisho pekee.
        for month in cfg.no_carry_months:
            if month < start_month or month > end_month:
                continue
            y, mo = int(month[:4]), int(month[5:7])
            weeks = month_weeks(y, mo, cfg.working_days_count, cfg.include_week5)
            if not weeks:
                continue
            if any(e.month == month and e.week_number is not None for e in entries):
                if not any(e.month == month and e.type == "MONTH_CLOSE" for e in entries):
                    last = week_span(cfg, month, weeks[-1])
                    entries.append(DebtEntry(
                        month=month, day=last.start, type="MONTH_CLOSE", sub=1,
                        notes="Carry over imezimwa: salio la kipindi hiki limefungwa mwisho wa mwezi",
                        driver_period_id=period.id,
                    ))
        for item in manual:
            if item.driver_period_id == period.id:
                common = dict(month=_month_of(item.day), day=item.day, notes=item.note,
                              driver_period_id=period.id)
                if item.kind == "MANUAL_PAYMENT":
                    entries.append(DebtEntry(type="MANUAL_PAYMENT", paid_debt=item.amount, **common))
                else:
                    entries.append(DebtEntry(type=item.kind, new_debt=item.amount, **common))
        for payment in payments:
            if payment.driver_period_id == period.id:
                entries.append(DebtEntry(month=_month_of(payment.day), day=payment.day,
                    type="MANUAL_PAYMENT", paid_debt=payment.amount,
                    notes=payment.note or "Malipo ya Deni", driver_period_id=period.id))
        rebuilt = rebuild_chain(entries, carry_over=0)
        balance = rebuilt[-1].remaining_debt if rebuilt else 0
        result[period.id] = {
            "balance": balance,
            "debt_added": sum(e.new_debt for e in rebuilt),
            "payments": sum(e.paid_debt for e in rebuilt),
            "entries": serialize_entries(rebuilt),
        }
    return result


def build_config(vehicle) -> VehicleConfig:
    """Builds the engine config from the database. Used by debt, reports and the Set Targets screen."""
    periods = [DriverPeriod(p.driver_name, p.from_date, p.id, p.to_date) for p in vehicle.driver_periods.all()]
    days = sorted(vehicle.active_days) if vehicle.active_days else list(range(vehicle.working_days_count))
    overrides = {(ws.month, ws.week_number): WeekOverride(active=ws.active_days, target=ws.target,
                                                          start=ws.start_date, end=ws.end_date, note=ws.note)
                 for ws in vehicle.week_settings.all()}
    return VehicleConfig(
        daily_target=vehicle.daily_target,
        working_days_count=len(days),
        include_week5=vehicle.include_week5,
        driver_periods=periods,
        no_carry_months=set(vehicle.no_carry_months),
        active_days=days,
        income_start=vehicle.income_start,
        income_end=vehicle.income_end,
        week_overrides=overrides,
    )
