"""Debt engine for vehicle income tracking.

Pure Python (no Django imports) so the rules can be tested in isolation.
All money is integer TZS. Debt history is COMPUTED from returns, lost days,
driver periods, week settings and carry-over. It is never trusted from a stored
copy, so editing or deleting income always changes the history.

Weekday numbers: 0 = Monday ... 6 = Sunday.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

CLOSING_TYPES = ("DRIVER_HANDOVER", "MONTH_CLOSE")


@dataclass
class Week:
    number: int
    start: date
    end: date


@dataclass
class ReturnRecord:          # money paid in by the driver on a given day
    day: date
    amount: int
    is_excess: bool = False
    record_month: str = ""               # month chosen on the form ("2026-10"); "" = old record
    week_number: Optional[int] = None    # week chosen on the form; None = old record
    confirmed: bool = False


@dataclass
class DriverPeriod:          # driver identity and work-period boundaries
    name: str
    from_date: date
    id: Optional[int] = None
    to_date: Optional[date] = None


@dataclass
class WeekOverride:          # one week's own settings (set by the user)
    active: Optional[List[int]] = None   # None = use the vehicle's working days
    target: Optional[int] = None         # None = automatic (daily target x working days)
    start: Optional[date] = None         # None = automatic start date
    end: Optional[date] = None           # None = automatic end date
    note: str = ""                       # reason for a reduced week target


@dataclass
class VehicleConfig:
    daily_target: int
    working_days_count: int = 6          # used when active_days is not given (6 = Mon-Sat)
    include_week5: bool = False
    driver_periods: List[DriverPeriod] = field(default_factory=list)
    no_carry_months: set = field(default_factory=set)   # {"2026-03", ...}
    active_days: Optional[List[int]] = None              # vehicle default, e.g. [0,1,2,3,4,5]
    income_start: Optional[date] = None                  # income period start (inclusive)
    income_end: Optional[date] = None                    # income period end (inclusive)
    week_overrides: Dict[Tuple[str, int], WeekOverride] = field(default_factory=dict)


@dataclass
class DebtEntry:
    month: str
    day: date                             # sort date
    type: str
    notes: str
    new_debt: int = 0
    paid_debt: int = 0
    previous_debt: int = 0
    remaining_debt: int = 0
    closed_debt: int = 0
    week_surplus: Optional[int] = None
    sub: int = 0                          # -1 handover, 0 normal, +1 month close
    week_number: Optional[int] = None
    confirmed: Optional[bool] = None     # week rows: True when every income record of the week is signed
    week_target: Optional[int] = None    # week rows: the target used for this week
    period_end: Optional[date] = None    # week rows: last day of the week (typed or automatic)
    week_days: Optional[int] = None      # week rows: working days used this week
    week_loss: Optional[int] = None
    driver_period_id: Optional[int] = None      # week rows: system main target minus target used (not debt)


def _in_week(r, m, w):
    """A record belongs to the week chosen on the form (month + week number).
    Old records without a chosen week fall back to their payment date."""
    if r.week_number is not None:
        return r.record_month == m and r.week_number == w.number
    return w.start <= r.day <= w.end


def month_weeks(year: int, month: int, working_days_count: int, include_week5: bool = False) -> List[Week]:
    """Monday-based weeks. Week 1 starts on the Monday on/before the 1st,
    or the following Monday if that Monday falls in the previous month.
    Each week spans `working_days_count` days (6 means Mon-Sat)."""
    first = date(year, month, 1)
    monday = first - timedelta(days=first.weekday())
    if monday.month != month:
        monday += timedelta(days=7)
    count = 5 if include_week5 else 4
    weeks = []
    for n in range(1, count + 1):
        start = monday + timedelta(days=7 * (n - 1))
        if n == 5 and start.month != month and not include_week5:
            break
        end = start + timedelta(days=working_days_count - 1)
        weeks.append(Week(n, start, end))
    return weeks


def week_span(cfg: "VehicleConfig", month: str, w: Week) -> Week:
    """The week's real dates: the start and end typed on the Set Targets screen, or the automatic ones."""
    ov = cfg.week_overrides.get((month, w.number))
    if ov is not None and ov.start is not None and ov.end is not None:
        return Week(w.number, ov.start, ov.end)
    return w


def driver_for(periods: Sequence[DriverPeriod], day: date) -> Optional[DriverPeriod]:
    if not periods:
        return None
    for p in sorted(periods, key=lambda p: p.from_date):
        if p.from_date <= day and (p.to_date is None or day <= p.to_date):
            return p
    return None


def months_between(start: str, end: str) -> List[str]:
    y, m = int(start[:4]), int(start[5:7])
    ey, em = int(end[:4]), int(end[5:7])
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def base_days(cfg: VehicleConfig) -> List[int]:
    """The vehicle's default working weekdays. Old vehicles without a list use Mon..(count)."""
    if cfg.active_days:
        return sorted(cfg.active_days)
    return list(range(cfg.working_days_count))


def resolve_week(cfg: VehicleConfig, month: str, week_number: int, lost: int):
    """Returns (active_days, automatic_target, target_used, override).
    Manual target (if the user typed one) is final: lost days are not deducted again.
    Automatic target = daily target x (active working days - lost days)."""
    ov = cfg.week_overrides.get((month, week_number))
    active = ov.active if (ov is not None and ov.active is not None) else base_days(cfg)
    auto = cfg.daily_target * max(0, len(active) - lost)
    target = ov.target if (ov is not None and ov.target is not None) else auto
    return active, auto, target, ov


def month_stats(cfg: VehicleConfig, month: str, lost_map: Dict[Tuple[str, int], int]) -> dict:
    """System view of one month, for the reports.
    theoretical_target: full target, no losses (daily x main working days x income weeks).
    real_target: the target written for each week (typed, or automatic after lost days).
    loss: theoretical minus real, per week, only where real is lower. Loss is NOT debt.
    theoretical_days / working_days: main days per week vs days actually worked after lost days."""
    y, mo = int(month[:4]), int(month[5:7])
    main = cfg.daily_target * cfg.working_days_count
    st = {"theoretical_target": 0, "real_target": 0, "loss": 0, "theoretical_days": 0, "working_days": 0}
    for base in month_weeks(y, mo, cfg.working_days_count, cfg.include_week5):
        w = week_span(cfg, month, base)
        if not in_income_window(cfg, w):
            continue
        lost = lost_map.get((month, w.number), 0)
        active, _, target, _ = resolve_week(cfg, month, w.number, lost)
        st["theoretical_target"] += main
        st["real_target"] += target
        st["loss"] += max(0, main - target)
        st["theoretical_days"] += cfg.working_days_count
        st["working_days"] += max(0, len(active) - lost)
    return st


def loss_for_month(cfg: VehicleConfig, month: str, lost_map: Dict[Tuple[str, int], int]) -> int:
    return month_stats(cfg, month, lost_map)["loss"]


def in_income_window(cfg: VehicleConfig, w: Week) -> bool:
    """A week counts only if it overlaps the income start/end dates (when they are set)."""
    last = w.end
    if cfg.income_start and last < cfg.income_start:
        return False
    if cfg.income_end and w.start > cfg.income_end:
        return False
    return True


def plan_month(cfg: VehicleConfig, month: str, lost_days: Dict[Tuple[str, int], int]) -> List[dict]:
    """Per-week plan for one month, used by the Set Targets screen."""
    y, mo = int(month[:4]), int(month[5:7])
    rows = []
    for base in month_weeks(y, mo, cfg.working_days_count, cfg.include_week5):
        w = week_span(cfg, month, base)
        lost = lost_days.get((month, w.number), 0)
        active, auto, target, ov = resolve_week(cfg, month, w.number, lost)
        rows.append({
            "week_number": w.number,
            "start": w.start.isoformat(),
            "end": w.end.isoformat(),
            "dates_manual": ov is not None and ov.start is not None and ov.end is not None,
            "active_days": active,
            "manual_target": ov.target if ov is not None else None,
            "auto_target": auto,
            "target": target,
            "lost_days": lost,
            "in_income_period": in_income_window(cfg, w),
            "note": ov.note if ov is not None else "",
        })
    return rows


def generate_entries(cfg: VehicleConfig, returns: Sequence[ReturnRecord],
                     lost_days: Dict[Tuple[str, int], int],
                     start_month: str, end_month: str) -> List[DebtEntry]:
    """One weekly deficit entry per week from start_month to end_month.
    Weeks outside the income period are skipped. Months with no income count as a full deficit."""
    out: List[DebtEntry] = []
    prev_name: Optional[str] = None
    first = True
    for m in months_between(start_month, end_month):
        y, mo = int(m[:4]), int(m[5:7])
        weeks = month_weeks(y, mo, cfg.working_days_count, cfg.include_week5)
        for base in weeks:
            w = week_span(cfg, m, base)
            if not in_income_window(cfg, w):
                continue
            period = driver_for(cfg.driver_periods, w.start)
            name = period.name if period else ""
            if not first and name != prev_name:
                out.append(DebtEntry(month=m, day=w.start, type="DRIVER_HANDOVER", sub=-1,
                                     week_number=w.number,
                                     notes=f'Dereva amebadilika kutoka "{prev_name or "hakuna"}" kwenda "{name or "hakuna"}"'))
            first = False
            prev_name = name

            in_week = [r for r in returns if _in_week(r, m, w)]
            income = sum(r.amount for r in in_week if not r.is_excess)
            excess_in = sum(r.amount for r in in_week if r.is_excess)
            lost = lost_days.get((m, w.number), 0)
            active, _, target, _ = resolve_week(cfg, m, w.number, lost)
            deficit = max(0, target - income)
            surplus = max(0, income - target) + excess_in
            if income < target:
                kind = "WEEKLY_DEFICIT"
            elif income > target:
                kind = "WEEKLY_EXCESS"
            elif excess_in > 0:
                kind = "EXCESS_PAYMENT"
            else:
                kind = "NO_CHANGE"
            out.append(DebtEntry(month=m, day=w.start, type=kind, week_number=w.number,
                                 new_debt=deficit, week_surplus=surplus, sub=0, week_target=target,
                                 period_end=w.end,
                                 week_days=max(0, len(active) - lost),
                                 week_loss=max(0, cfg.daily_target * cfg.working_days_count - target),
                                 confirmed=(all(r.confirmed for r in in_week) if in_week else None),
                                 notes=(f"Dereva: {name} - " if name else "") +
                                       f"Week {w.number}: Income {income} vs Target {target}",
                                 driver_period_id=period.id if period else None))
        if m in cfg.no_carry_months and weeks:
            last = weeks[-1]
            last_period = driver_for(cfg.driver_periods, last.start)
            out.append(DebtEntry(month=m, day=last.start, type="MONTH_CLOSE", sub=1,
                                 notes="Carry over imezimwa: deni lililobaki limefungwa mwisho wa mwezi",
                                 driver_period_id=last_period.id if last_period else None))
    return out


def rebuild_chain(entries: List[DebtEntry], carry_over: int = 0) -> List[DebtEntry]:
    """Sort and run the balance through every entry. Closing entries move the
    balance to closed_debt and restart it at zero."""
    ordered = sorted(entries, key=lambda e: (e.month, e.day, e.sub))
    running = carry_over
    for e in ordered:
        e.previous_debt = running
        if e.type in CLOSING_TYPES:
            e.closed_debt = running
            e.paid_debt = 0
            e.new_debt = 0
            running = 0
            e.remaining_debt = 0
            continue
        running += e.new_debt
        if e.week_surplus is not None:
            pay = min(running, e.week_surplus)
        else:
            pay = min(running, e.paid_debt)
        e.paid_debt = pay
        running -= pay
        e.remaining_debt = running
    return ordered
