"""Business report graphs for PDF, matching the interactive Graphs tab.

The PDF keeps the same visual language and key comparisons as GraphsView:
monthly trends, expense mix, target comparisons, quarterly performance,
debt movement, weekly income and vehicle-level performance.
"""
import math
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle

from fleet.reports import MONTHS_SW

NAVY = colors.HexColor("#102B50")
TARGET = NAVY
INCOME = colors.HexColor("#16A36A")
ORANGE = colors.HexColor("#F97316")
BLUE = colors.HexColor("#3B82F6")
PURPLE = colors.HexColor("#8B5CF6")
TEAL = colors.HexColor("#0F9D9A")
AMBER = colors.HexColor("#D97706")
SLATE = colors.HexColor("#64748b")
GRID = colors.HexColor("#e8edf4")
PIE_COLORS = [NAVY, ORANGE, INCOME, BLUE, PURPLE, TEAL, AMBER, colors.HexColor("#64748b")]
VEHICLE_COLORS = [NAVY, ORANGE, INCOME, BLUE, PURPLE, TEAL, AMBER, colors.HexColor("#64748b")]
CHART_H = 78 * mm


def _tsh(n):
    return f"TSh {round(n or 0):,}"


def _k(v):
    a = abs(v)
    if a >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if a >= 1_000:
        return f"{v / 1_000:.0f}k"
    return f"{v:.0f}"


def _label(ym):
    return f"{MONTHS_SW[int(ym[5:7]) - 1][:3]} {ym[2:4]}"


def _quarter(ym):
    return f"Q{(int(ym[5:7]) - 1) // 3 + 1} {ym[:4]}"


def _axis(vmax):
    if vmax <= 0:
        return 5000, 1000
    raw = vmax / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    return step * 5, step


def _legend(pairs, x, y):
    lg = Legend()
    lg.x, lg.y = x, y
    lg.fontName = "Helvetica"
    lg.fontSize = 7.5
    lg.colorNamePairs = pairs
    lg.dxTextSpace = 4
    lg.deltay = 11
    return lg


def _setup_axes(ch, labels, top, step):
    ch.categoryAxis.categoryNames = labels
    ch.categoryAxis.labels.fontName = "Helvetica"
    ch.categoryAxis.labels.fontSize = 7
    ch.categoryAxis.labels.fillColor = SLATE
    ch.valueAxis.valueMin = 0
    ch.valueAxis.valueMax = top
    ch.valueAxis.valueStep = step
    ch.valueAxis.labelTextFormat = _k
    ch.valueAxis.labels.fontName = "Helvetica"
    ch.valueAxis.labels.fontSize = 7
    ch.valueAxis.labels.fillColor = SLATE
    ch.valueAxis.strokeColor = GRID
    ch.categoryAxis.strokeColor = GRID
    ch.valueAxis.gridStrokeColor = GRID
    ch.valueAxis.gridStrokeWidth = 0.45


def _bars(labels, series, width, height=CHART_H):
    if not labels or not series:
        return None
    d = Drawing(width, height)
    top, step = _axis(max([0] + [v for _, _, vals in series for v in vals]))
    legend_w = min(150, max(105, width * 0.20))
    ch = VerticalBarChart()
    ch.x, ch.y = 48, 30
    ch.width, ch.height = width - legend_w - 58, height - 44
    ch.data = [vals for _, _, vals in series]
    _setup_axes(ch, labels, top, step)
    ch.groupSpacing = 7
    ch.barSpacing = 2
    for i, (_, color, _) in enumerate(series):
        ch.bars[i].fillColor = color
        ch.bars[i].strokeColor = None
    d.add(ch)
    d.add(_legend([(color, name) for name, color, _ in series],
                  width - legend_w + 4, height - 24))
    return d


def _lines(labels, series, width, height=CHART_H):
    if not labels or not series:
        return None
    d = Drawing(width, height)
    top, step = _axis(max([0] + [v for _, _, vals in series for v in vals]))
    legend_w = min(150, max(105, width * 0.20))
    ch = HorizontalLineChart()
    ch.x, ch.y = 48, 30
    ch.width, ch.height = width - legend_w - 58, height - 44
    ch.data = [vals for _, _, vals in series]
    _setup_axes(ch, labels, top, step)
    for i, (_, color, _) in enumerate(series):
        ch.lines[i].strokeColor = color
        ch.lines[i].strokeWidth = 2.3
        ch.lines[i].symbol = makeMarker("FilledCircle")
        ch.lines[i].symbol.fillColor = color
        ch.lines[i].symbol.strokeColor = colors.white
        ch.lines[i].symbol.size = 5
    d.add(ch)
    d.add(_legend([(color, name) for name, color, _ in series],
                  width - legend_w + 4, height - 24))
    return d


def _pie(items, width):
    items = [(str(name), amount) for name, amount in items if amount > 0]
    if not items:
        return None
    d = Drawing(width, CHART_H)
    total = sum(amount for _, amount in items)
    pie = Pie()
    pie.x, pie.y = 28, 9
    pie.width = pie.height = CHART_H - 18
    pie.data = [amount for _, amount in items]
    pie.slices.strokeWidth = 1
    pie.slices.strokeColor = colors.white
    for i in range(len(items)):
        pie.slices[i].fillColor = PIE_COLORS[i % len(PIE_COLORS)]
    d.add(pie)
    legend_pairs = [
        (PIE_COLORS[i % len(PIE_COLORS)],
         f"{escape(name)[:26]}: {_tsh(amount)} ({amount / total * 100:.1f}%)")
        for i, (name, amount) in enumerate(items)
    ]
    d.add(_legend(legend_pairs, pie.x + pie.width + 32, CHART_H - 28))
    return d


def _block(title, drawing, S):
    if drawing is None:
        return []
    return [KeepTogether([Paragraph(escape(title), S["h2"]), drawing, Spacer(1, 7)])]


def _analysis(report, S):
    rows = report.get("series") or []
    if not rows:
        return []
    target = sum(r.get("target", 0) for r in rows)
    income = sum(r.get("collected", 0) for r in rows)
    spend = sum(r.get("expenses", 0) + r.get("personal", r.get("collected", 0) - r.get("expenses", 0) - r.get("lost_amount", 0) - r.get("profit", 0)) for r in rows)
    profit = sum(r.get("profit", 0) for r in rows)
    ach = income / target * 100 if target else 0
    hit = sum(1 for r in rows if r.get("target", 0) and r.get("collected", 0) >= r.get("target", 0))
    best = max(rows, key=lambda r: r.get("collected", 0))
    worst = min(rows, key=lambda r: r.get("collected", 0))
    last = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    spend_pct = spend / income * 100 if income else 0
    margin = profit / income * 100 if income else 0
    lines = [
        f"Umefikia <b>{ach:.1f}%</b> ya target: {_tsh(income)} kati ya {_tsh(target)}.",
        f"Miezi <b>{hit}</b> kati ya {len(rows)} ilifikia target kamili.",
        f"Mwezi bora ni <b>{_label(best['month'])}</b> ({_tsh(best.get('collected', 0))}); "
        f"dhaifu ni <b>{_label(worst['month'])}</b> ({_tsh(worst.get('collected', 0))}).",
        f"Wastani wa mapato kwa mwezi: <b>{_tsh(income / len(rows))}</b>.",
    ]
    if prev and prev.get("collected", 0) > 0:
        change = (last.get("collected", 0) - prev["collected"]) / prev["collected"] * 100
        lines.append(f"Mwezi wa mwisho ({_label(last['month'])}) umebadilika <b>{change:+.1f}%</b> ukilinganisha na uliopita.")
    lines.append(f"Matumizi ni <b>{spend_pct:.1f}%</b> ya mapato; faida halisi ni <b>{margin:.1f}%</b> ya mapato.")
    if ach < 60:
        lines.append("Pendekezo: target haifikiwi. Pitia siku zilizopotea na uwezo wa magari kabla ya kuweka target mpya.")
    if spend_pct > 50:
        lines.append("Pendekezo: matumizi ni makubwa. Pitia gharama za service, matairi na bima.")
    if report.get("totals", {}).get("outstanding", 0) > 0:
        lines.append(f"Deni lililobaki mwishoni: <b>{_tsh(report['totals']['outstanding'])}</b>.")
    body = [Paragraph("• " + line, S["note"]) for line in lines]
    return [KeepTogether([Paragraph("Uchambuzi wa Kipindi", S["h2"])] + body), Spacer(1, 8)]


def _weekly_chart(report, width):
    vehicles = [v for v in report.get("vehicles", []) if v.get("weeks")]
    if not vehicles:
        return None
    n = max(v.get("week_count") or 0 for v in vehicles) or 4
    labels = [f"Wiki {i}" for i in range(1, n + 1)]
    series = []
    for i, v in enumerate(vehicles):
        by_no = {w["number"]: w["amount"] for w in v.get("weeks", [])}
        series.append((str(v.get("name") or f"Gari {i + 1}"), VEHICLE_COLORS[i % len(VEHICLE_COLORS)],
                       [by_no.get(k, 0) for k in range(1, n + 1)]))
    return _lines(labels, series, width, height=82 * mm)


def _expense_items_table(items, width, S):
    items = [it for it in items if it.get("amount", 0) > 0]
    if not items:
        return None
    total = sum(it["amount"] for it in items)
    rows = [[Paragraph("Aina", S["head"]), Paragraph("Maelezo", S["head"]),
             Paragraph("Kiasi", S["head"]), Paragraph("%", S["head"])]]
    for it in items:
        rows.append([
            Paragraph(escape(str(it.get("category") or "")), S["note"]),
            Paragraph(escape(str(it.get("description") or "")), S["note"]),
            Paragraph(_tsh(it["amount"]), S["cellr"]),
            Paragraph(f"{it.get('pct', 0):.1f}%", S["cellr"]),
        ])
    rows.append([Paragraph("<b>JUMLA</b>", S["cell"]), "",
                 Paragraph(f"<b>{_tsh(total)}</b>", S["cellr"]),
                 Paragraph("<b>100%</b>", S["cellr"])])
    table = Table(rows, colWidths=[width * .20, width * .48, width * .20, width * .12], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d1fae5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), NAVY),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f8fafc")]),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ecfdf5")),
        ("GRID", (0, 0), (-1, -1), .25, GRID),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def chart_flowables(report: dict, S: dict, width, exp_rows) -> list:
    rows = report.get("series") or []
    if not rows:
        return []
    labels = [_label(r["month"]) for r in rows]
    out = _analysis(report, S)

    # Monthly income trend, including target and actual income.
    if len(rows) > 1:
        out += _block("Mwenendo wa Mapato dhidi ya Target", _lines(labels, [
            ("Mapato", INCOME, [r.get("collected", 0) for r in rows]),
            ("Target", TARGET, [r.get("target", 0) for r in rows]),
        ], width), S)
    else:
        weekly = _weekly_chart(report, width)
        if weekly:
            out += _block("Mapato ya Wiki kwa Kila Gari", weekly, S)

    # Expense category distribution.
    pie = _pie(exp_rows, width)
    if pie:
        out += _block("Mgawanyo wa Matumizi kwa Kategoria", pie, S)
    else:
        out += _block("Mgawanyo wa Matumizi kwa Kategoria",
                      Paragraph("Hakuna matumizi yaliyorekodiwa kwa kipindi hiki.", S["note"]), S)

    # Monthly target versus actual.
    if len(rows) > 1:
        out += _block("Target dhidi ya Mapato kwa Mwezi", _bars(labels, [
            ("Target", TARGET, [r.get("target", 0) for r in rows]),
            ("Mapato", INCOME, [r.get("collected", 0) for r in rows]),
        ], width), S)

        # Quarterly totals, matching the Graphs tab when six or more months are selected.
        if len(rows) >= 6:
            order, agg = [], {}
            for r in rows:
                q = _quarter(r["month"])
                if q not in agg:
                    agg[q] = {"target": 0, "collected": 0}
                    order.append(q)
                agg[q]["target"] += r.get("target", 0)
                agg[q]["collected"] += r.get("collected", 0)
            out += _block("Mapato kwa Robo ya Mwaka", _bars(order, [
                ("Target", TARGET, [agg[q]["target"] for q in order]),
                ("Mapato", INCOME, [agg[q]["collected"] for q in order]),
            ], width), S)

        # Debt inflow versus repayments.
        out += _block("Deni Jipya dhidi ya Malipo ya Deni", _bars(labels, [
            ("Deni jipya", AMBER, [r.get("new_debt", 0) for r in rows]),
            ("Malipo ya deni", BLUE, [r.get("debt_payments", 0) for r in rows]),
        ], width), S)

        # Profit trend is useful when all monthly values are non-negative;
        # the compact PDF axis intentionally starts at zero.
        if all(r.get("profit", 0) >= 0 for r in rows):
            out += _block("Mwenendo wa Faida Halisi", _lines(labels, [
                ("Faida", INCOME, [r.get("profit", 0) for r in rows]),
            ], width), S)

    # Vehicle-level target versus actual comparison.
    vehicles = report.get("vehicles") or []
    if vehicles:
        vlabels = [str(v.get("name") or f"Gari {i + 1}")[:16] for i, v in enumerate(vehicles)]
        out += _block("Target dhidi ya Mapato kwa Kila Gari", _bars(vlabels, [
            ("Target", TARGET, [v.get("target", 0) for v in vehicles]),
            ("Mapato", INCOME, [v.get("collected", 0) for v in vehicles]),
        ], width, height=85 * mm), S)

    items = report.get("expense_items") or []
    table = _expense_items_table(items, width, S)
    if table:
        out.append(Paragraph("Matumizi Yote kwa Maelezo", S["h2"]))
        out.append(table)
        out.append(Spacer(1, 9))
    return out
