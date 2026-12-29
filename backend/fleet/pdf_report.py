"""Downloadable PDF of a report (A4 landscape). Uses the dict produced by reports.build_report."""
from datetime import date
from functools import partial
from io import BytesIO
import base64
import re
from xml.sax.saxutils import escape

from reportlab.lib.utils import ImageReader

from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether, Image)

from fleet.reports import MONTHS_SW
from fleet.pdf_charts import chart_flowables

NAVY = colors.HexColor("#0f172a")
INDIGO = colors.HexColor("#4f46e5")
EMERALD = colors.HexColor("#059669")
RED = colors.HexColor("#dc2626")
AMBER = colors.HexColor("#d97706")
SLATE = colors.HexColor("#64748b")
LINE = colors.HexColor("#e2e8f0")
ZEBRA = colors.HexColor("#fffbeb")
HEADER_BG = colors.HexColor("#d1fae5")
BRAND = colors.HexColor("#047857")
BRAND_DARK = colors.HexColor("#064e3b")
BRAND_PALE = colors.HexColor("#ecfdf5")
GOLD = colors.HexColor("#f59e0b")
TRACK = colors.HexColor("#e2e8f0")
PAGE_W, PAGE_H = landscape(A4)
MARGIN = 14 * mm
AVAIL = PAGE_W - 2 * MARGIN

S = {
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=NAVY, spaceAfter=2),
    "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=9, leading=12, textColor=SLATE),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=NAVY,
                         spaceBefore=12, spaceAfter=6),
    "info": ParagraphStyle("info", fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#1e3a8a"),
                           backColor=colors.HexColor("#eff6ff"), borderPadding=(6, 6, 6, 6), spaceAfter=8),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=8.6, textColor=NAVY),
    "cellr": ParagraphStyle("cellr", fontName="Helvetica", fontSize=7.2, leading=8.6, textColor=NAVY, alignment=TA_RIGHT),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=6.8, leading=8, textColor=colors.HexColor("#1c1917"),
                           alignment=TA_CENTER),
    "kl": ParagraphStyle("kl", fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=SLATE),
    "kv": ParagraphStyle("kv", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=NAVY),
    "kp": ParagraphStyle("kp", fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=SLATE),
    "note": ParagraphStyle("note", fontName="Helvetica", fontSize=7.5, leading=10, textColor=SLATE, spaceAfter=3),
}


def _safe_text(value) -> str:
    """Escape user-controlled text before passing it to ReportLab Paragraph."""
    return escape(str(value if value is not None else ""))


def tsh(n) -> str:
    return f"TSh {round(n or 0):,}"


def neg(n) -> str:
    return f"({tsh(n)})" if n else tsh(0)


def pct(part, whole) -> float:
    return (part / whole * 100) if whole and whole > 0 else 0.0


def pct_txt(part, whole) -> str:
    return f"{pct(part, whole):.1f}%"


def tone(p: float):
    if p >= 90:
        return EMERALD
    if p >= 60:
        return AMBER
    return RED


def bar(width: float, p: float, color, h: float = 5):
    p = max(0.0, min(100.0, p))
    d = Drawing(width, h)
    d.add(Rect(0, 0, width, h, rx=h / 2, ry=h / 2, fillColor=TRACK, strokeColor=None))
    if p > 0:
        d.add(Rect(0, 0, max(h, width * p / 100), h, rx=h / 2, ry=h / 2, fillColor=color, strokeColor=None))
    return d


def _kpi_value(metric, key):
    value = metric.get(key)
    if value is None:
        return "—"
    unit = metric.get("unit")
    if unit == "currency":
        return tsh(value)
    if unit == "percent":
        return f"{float(value):.1f}%"
    if unit == "ratio":
        return f"{float(value):.2f} : 1"
    return _safe_text(value)


def _enterprise_kpi_table(kpis, width):
    metrics = (kpis or {}).get("metrics") or []
    if not metrics:
        return None
    small = ParagraphStyle("kpi_small", parent=S["note"], fontSize=6.4, leading=8)
    value_style = ParagraphStyle("kpi_value", parent=S["cellr"], fontSize=6.5, leading=8)
    rows = [[Paragraph(label, S["head"]) for label in
             ("KPI / KIPIMO", "THAMANI SASA", "KIPINDI KILICHOPITA", "LENGO", "HALI", "MAANA NA HATUA")]]
    status_colors = {
        "good": "#dcfce7", "watch": "#fef3c7", "poor": "#fee2e2",
        "neutral": "#f1f5f9", "insufficient": "#f1f5f9",
        "not_started": "#f1f5f9", "not_applicable": "#f1f5f9",
    }
    for metric in metrics:
        meaning = metric.get("meaning") or ""
        impact = metric.get("impact") or ""
        action = metric.get("action") or ""
        details = [meaning]
        if impact and impact != meaning:
            details.append("Inaashiria: " + impact)
        if action:
            details.append("Hatua: " + action)
        details_text = "<br/>".join(_safe_text(item) for item in details if item)
        status = _safe_text(metric.get("status_label") or "Haijapimwa")
        rows.append([
            Paragraph(f"<b>{_safe_text(metric.get('title') or metric.get('code') or 'KPI')}</b>", small),
            Paragraph(_kpi_value(metric, "value"), value_style),
            Paragraph(_kpi_value(metric, "previous_value"), value_style),
            Paragraph(_kpi_value(metric, "target"), value_style),
            Paragraph(f"<b>{status}</b>", small),
            Paragraph(details_text or "Hakuna maelezo ya kutosha.", small),
        ])
    col_widths = [width * .17, width * .105, width * .13, width * .09, width * .105, width * .40]
    table = Table(rows, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for index, metric in enumerate(metrics, start=1):
        style.append(("BACKGROUND", (0, index), (-1, index),
                      colors.HexColor(status_colors.get(metric.get("status"), "#ffffff"))
                      if metric.get("status") in ("good", "watch", "poor") else
                      (colors.white if index % 2 else colors.HexColor("#f8fafc"))))
    table.setStyle(TableStyle(style))
    return table



def _budget_comparison_table(report, width):
    """Render owner-wide Budget page figures using the same budget plans and paid actuals."""
    if not report.get("budget_comparison_available", True):
        return None

    categories = {
        "business": [
            ("service", "Service na vipuri"), ("tairi", "Matairi"), ("bima", "Bima"),
            ("gov_tra", "TRA"), ("gov_maegesho", "Maegesho"),
            ("gov_wrong_parking", "Wrong Parking Fine"), ("gov_police", "Police Fine"),
            ("deni", "Kulipa madeni"), ("mengineyo", "Matumizi mengine"),
        ],
        "personal": [
            ("binafsi", "Matumizi binafsi"), ("chakula", "Chakula"), ("ofisi", "Ofisi"),
            ("mgonjwa", "Mgonjwa"), ("hospitali", "Hospitali"), ("michango", "Michango"),
            ("vocha", "Vocha"), ("umeme", "Umeme"), ("maji", "Maji"),
            ("mavazi", "Mavazi"), ("makato", "Makato"), ("mengineyo", "Mengineyo"),
        ],
    }
    plans = {}
    for plan in report.get("budget_plans") or []:
        key = (plan.get("scope"), plan.get("category"))
        plans[key] = plans.get(key, 0) + float(plan.get("amount") or 0)
    actuals = report.get("budget_actuals") or {}
    rows = [[Paragraph(label, S["head"]) for label in
             ("AINA YA MATUMIZI", "BAJETI", "KILICHOLIPWA", "SALIO / ZIADA", "% IMETUMIKA")]]
    total_budget = total_actual = 0
    for scope, entries in categories.items():
        actual_scope = actuals.get(scope) or {}
        for code, label in entries:
            budget = plans.get((scope, code), 0)
            actual = float(actual_scope.get(code) or 0)
            if budget <= 0 and actual <= 0:
                continue
            total_budget += budget
            total_actual += actual
            balance = budget - actual
            ratio = f"{actual / budget * 100:.1f}%" if budget > 0 else "Haijawekwa"
            balance_text = f"({tsh(abs(balance))})" if balance < 0 else tsh(balance)
            rows.append([
                Paragraph(_safe_text(label if scope == "business" else f"Binafsi · {label}"), S["cell"]),
                Paragraph(tsh(budget) if budget > 0 else "—", S["cellr"]),
                Paragraph(tsh(actual), S["cellr"]),
                Paragraph(balance_text, S["cellr"]),
                Paragraph(ratio, S["cellr"]),
            ])
    if len(rows) == 1:
        return None
    total_balance = total_budget - total_actual
    rows.append([
        Paragraph("<b>JUMLA</b>", S["cell"]),
        Paragraph(f"<b>{tsh(total_budget)}</b>", S["cellr"]),
        Paragraph(f"<b>{tsh(total_actual)}</b>", S["cellr"]),
        Paragraph(f"<b>{'(' + tsh(abs(total_balance)) + ')' if total_balance < 0 else tsh(total_balance)}</b>", S["cellr"]),
        Paragraph(f"<b>{total_actual / total_budget * 100:.1f}%</b>" if total_budget > 0 else "—", S["cellr"]),
    ])
    return _table(rows, [width * .30, width * .18, width * .19, width * .19, width * .14], total=True)


def _logo_bytes(report):
    logo = report.get("business_logo") or ""
    match = re.match(r"^data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=]+)$", logo)
    if not match:
        return None
    try:
        return BytesIO(base64.b64decode(match.group(1), validate=True))
    except Exception:
        return None


def _header_footer(canvas, doc, report):
    canvas.saveState()
    header_h = 18 * mm
    canvas.setFillColor(BRAND_DARK)
    canvas.rect(0, PAGE_H - header_h, PAGE_W, header_h, fill=1, stroke=0)
    canvas.setFillColor(GOLD)
    canvas.rect(0, PAGE_H - header_h, PAGE_W, 1.3 * mm, fill=1, stroke=0)
    logo_stream = _logo_bytes(report)
    text_x = MARGIN
    if logo_stream:
        try:
            canvas.drawImage(ImageReader(logo_stream), MARGIN, PAGE_H - 15.5 * mm,
                             width=12 * mm, height=12 * mm, preserveAspectRatio=True,
                             anchor="c", mask="auto")
            text_x += 16 * mm
        except Exception:
            pass
    name = str(report.get("business_name") or "Usafiri360").strip()
    right_title = f"{report.get('title', 'Ripoti')}: {report.get('subtitle', '')}"
    max_name_w = PAGE_W - MARGIN - text_x - 82 * mm
    font_size = 11
    while font_size > 7 and canvas.stringWidth(name.upper(), "Helvetica-Bold", font_size) > max_name_w:
        font_size -= 0.5
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", font_size)
    canvas.drawString(text_x, PAGE_H - 10.5 * mm, name.upper())
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#d1fae5"))
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 10.5 * mm, right_title[:90])
    canvas.setStrokeColor(colors.HexColor("#a7f3d0"))
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 9.5 * mm, PAGE_W - MARGIN, 9.5 * mm)
    canvas.setFillColor(SLATE)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(MARGIN, 6 * mm, f"Imetolewa {report['generated']} · {name} · Ripoti ya biashara")
    canvas.drawRightString(PAGE_W - MARGIN, 6 * mm, f"Ukurasa {doc.page}")
    canvas.restoreState()


def _table(rows, widths, header_rows=1, total=False):
    t = Table(rows, colWidths=widths, repeatRows=header_rows)
    style = [
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), HEADER_BG),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, header_rows), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(header_rows, len(rows)):
        if (i - header_rows) % 2 == 1:
            style.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    if total:
        last = len(rows) - 1
        style += [("BACKGROUND", (0, last), (-1, last), colors.HexColor("#fde68a")),
                  ("LINEABOVE", (0, last), (-1, last), 1, NAVY)]
    t.setStyle(TableStyle(style))
    return t


def _kpi_card(label, value, caption, p, color, width):
    cell = [
        Paragraph(label.upper(), S["kl"]),
        Spacer(1, 3),
        Paragraph(value, S["kv"]),
        Spacer(1, 2),
        Paragraph(f"<font color='{color.hexval().replace('0x', '#')}'><b>{p:.1f}%</b></font> {caption}", S["kp"]),
        Spacer(1, 5),
        bar(width - 16, p, color),
    ]
    return cell


def build_pdf(report: dict) -> bytes:
    t = report["totals"]
    vehicles = report["vehicles"]
    single = report.get("single_month", False)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=25 * mm, bottomMargin=14 * mm,
                            title=f"{report['title']} {report['subtitle']}", author=report["business_name"])
    story = []

    # --- title block -------------------------------------------------------
    f, to = report["from"], report["to"]
    if f == to:
        y, mo = int(f[:4]), int(f[5:7])
        period = f"{MONTHS_SW[mo - 1]} {y}"
    else:
        period = f"{f} hadi {to}"
    scope = report["vehicles"][0]["name"] if report.get("vehicle_id") and vehicles else "Magari yote"
    # Escape user-controlled text before ReportLab parses Paragraph markup.
    safe_business_name = escape(str(report.get('business_name') or 'Usafiri360'))
    safe_scope = escape(str(scope))
    logo_stream = _logo_bytes(report)
    if logo_stream:
        try:
            logo_flowable = Image(logo_stream, width=20 * mm, height=20 * mm, kind="proportional")
        except Exception:
            logo_flowable = Paragraph("<b>U360</b>", ParagraphStyle("brandmark", parent=S["h1"], textColor=BRAND))
    else:
        logo_flowable = Paragraph("<b>U360</b>", ParagraphStyle("brandmark", parent=S["h1"], textColor=BRAND, fontSize=15))
    brand_name_style = ParagraphStyle("brand_name", parent=S["h1"], fontSize=18, leading=21,
                                       textColor=BRAND_DARK, spaceAfter=3)
    report_title_style = ParagraphStyle("report_title", parent=S["sub"], fontName="Helvetica-Bold",
                                        fontSize=10, leading=13, textColor=NAVY)
    brand_details = [
        Paragraph(safe_business_name, brand_name_style),
        Paragraph(f"{_safe_text(report['title'])}: {_safe_text(report['subtitle'])}", report_title_style),
        Paragraph(f"Kipindi: {_safe_text(period)}  ·  Wigo: {_safe_text(scope)}", S["sub"]),
    ]
    title_table = Table([[logo_flowable, brand_details]], colWidths=[25 * mm, AVAIL - 25 * mm])
    title_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND_PALE),
        ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#a7f3d0")),
        ("LINEBEFORE", (1, 0), (1, 0), 1.2, BRAND),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(title_table)
    story.append(Spacer(1, 10))

    # --- KPI cards with percentages -----------------------------------------
    gap = 8
    cw = (AVAIL - 3 * gap) / 4
    profit_m = pct(t["profit"], t["collected"])
    kpis = [
        ("Income vs Target", tsh(t["collected"]), f"of target {tsh(t['target'])}",
         pct(t["collected"], t["target"]), EMERALD),
        ("Expenditure of Income", tsh(t["expenses"] + t["personal"]), "share of income",
         pct(t["expenses"] + t["personal"], t["collected"]), AMBER),
        ("Loss of Target", tsh(t["lost_amount"]), f"days lost: {t['lost_days']}",
         pct(t["lost_amount"], t["target"]), RED),
        ("Profit Margin", tsh(t["profit"]), "net profit of income", profit_m, EMERALD if t["profit"] >= 0 else RED),
    ]
    cards = [[_kpi_card(*k[:2], k[2], k[3], k[4], cw) for k in kpis]]
    kt = Table(cards, colWidths=[cw] * 4, hAlign="LEFT")
    kt.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.8, LINE), ("BOX", (1, 0), (1, 0), 0.8, LINE),
        ("BOX", (2, 0), (2, 0), 0.8, LINE), ("BOX", (3, 0), (3, 0), 0.8, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBEFORE", (1, 0), (1, 0), 0, colors.white),
    ]))
    story.append(kt)
    story.append(Spacer(1, 8))

    # second row: profit percentage cards
    pcards = [
        ("Gross margin (before loss)", pct(t["collected"] - t["expenses"] - t["personal"], t["collected"]),
         "(collected - expenses - personal) / collected", False),
        ("Net profit margin", profit_m, "profit / collected income", False),
        ("Collection rate", pct(t["collected"], t["target"]), "collected / target", False),
        ("Debt ratio", pct(t["outstanding"], t["target"]), "ending debt / target", True),
    ]
    prow = []
    for label, p, note, is_debt in pcards:
        col = RED if is_debt else tone(p)
        prow.append([Paragraph(label.upper(), S["kl"]), Spacer(1, 2),
                     Paragraph(f"{p:.1f}%", ParagraphStyle("pv", parent=S["kv"], fontSize=12, leading=14, textColor=col)),
                     Paragraph(note, S["kp"]), Spacer(1, 4), bar(cw - 16, p, col, 4)])
    pt = Table([prow], colWidths=[cw] * 4, hAlign="LEFT")
    pt.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.8, LINE), ("BOX", (1, 0), (1, 0), 0.8, LINE),
        ("BOX", (2, 0), (2, 0), 0.8, LINE), ("BOX", (3, 0), (3, 0), 0.8, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(pt)
    story.append(Spacer(1, 7))

    # --- Vehicle Performance ----------------------------------------------
    story.append(Paragraph("Income Table · Vehicle Performance", S["h2"]))
    if single:
        info = ("<b>Week dates:</b> Weekly income is the income recorded for each week of the month "
                "(excess is not counted). % Achieved = total income / monthly target.")
    else:
        info = ("<b>Period:</b> Income, debt and losses are summed across the whole period. "
                "% Achieved = total income / target of the period.")
    story.append(Paragraph(info, S["info"]))
    if single:
        maxw = max([v["week_count"] for v in vehicles] or [4])
        head = ["Vehicle", "Type", "Working Days", "Weekly Target", "Monthly Target"] + \
               [f"Week {n}" for n in range(1, maxw + 1)] + \
               ["Total Income", "% Achieved", "Days Lost", "Loss Amount", "Debt", "Excess", "Running Debt"]
    else:
        head = ["Vehicle", "Type", "Working Days", "Weekly Target", "Target", "Total Income", "% Achieved",
                "Days Lost", "Loss Amount", "New Debt", "Payments", "Excess", "Ending Debt"]
    rows = [[Paragraph(h.upper(), S["head"]) for h in head]]
    sums = {"wt": 0, "tg": 0, "inc": 0, "lost_d": 0, "lost_a": 0, "debt": 0, "exc": 0, "run": 0, "pay": 0}
    week_sums = {}
    for v in vehicles:
        p = pct(v["collected"], v["target"])
        sums["wt"] += v["weekly_target"]; sums["tg"] += v["target"]; sums["inc"] += v["collected"]
        sums["lost_d"] += v["lost_days"]; sums["lost_a"] += v["lost_amount"]; sums["debt"] += v["new_debt"]
        sums["exc"] += v["excess"]; sums["run"] += v["outstanding"]; sums["pay"] += v["debt_payments"]
        base = [Paragraph(f"<b>{_safe_text(v['name'])}</b>", S["cell"]), Paragraph(_safe_text(v["type"]), S["cell"]),
                Paragraph(f"{v['working_days']}/{v['working_days']}", S["cell"]),
                Paragraph(tsh(v["weekly_target"]), S["cellr"]), Paragraph(tsh(v["target"]), S["cellr"])]
        if single:
            by_num = {w["number"]: w["amount"] for w in v["weeks"]}
            wk = []
            for n in range(1, maxw + 1):
                if n <= v["week_count"]:
                    wk.append(Paragraph(tsh(by_num.get(n, 0)), S["cellr"]))
                    week_sums[n] = week_sums.get(n, 0) + by_num.get(n, 0)
                else:
                    wk.append(Paragraph("-", S["cellr"]))
            rest = [Paragraph(f"<b>{tsh(v['collected'])}</b>", S["cellr"]),
                    Paragraph(f"<font color='{tone(p).hexval().replace('0x', '#')}'><b>{p:.1f}%</b></font>", S["cellr"]),
                    Paragraph(str(v["lost_days"]), S["cellr"]), Paragraph(neg(v["lost_amount"]), S["cellr"]),
                    Paragraph(tsh(v["new_debt"]), S["cellr"]), Paragraph(tsh(v["excess"]), S["cellr"]),
                    Paragraph(tsh(v["outstanding"]), S["cellr"])]
            rows.append(base + wk + rest)
        else:
            rest = [Paragraph(f"<b>{tsh(v['collected'])}</b>", S["cellr"]),
                    Paragraph(f"<font color='{tone(p).hexval().replace('0x', '#')}'><b>{p:.1f}%</b></font>", S["cellr"]),
                    Paragraph(str(v["lost_days"]), S["cellr"]), Paragraph(neg(v["lost_amount"]), S["cellr"]),
                    Paragraph(tsh(v["new_debt"]), S["cellr"]), Paragraph(tsh(v["debt_payments"]), S["cellr"]),
                    Paragraph(tsh(v["excess"]), S["cellr"]), Paragraph(tsh(v["outstanding"]), S["cellr"])]
            rows.append(base + rest)
    if vehicles:
        P = lambda s: Paragraph(f"<b>{s}</b>", S["cellr"])
        tp = pct(sums["inc"], sums["tg"])
        if single:
            wcols = [P(tsh(week_sums.get(n, 0))) for n in range(1, maxw + 1)]
            rows.append([Paragraph("<b>TOTAL</b>", S["cell"]), "", "", P(tsh(sums["wt"])), P(tsh(sums["tg"]))]
                        + wcols + [P(tsh(sums["inc"])), P(f"{tp:.1f}%"), P(str(sums["lost_d"])), P(neg(sums["lost_a"])),
                                   P(tsh(sums["debt"])), P(tsh(sums["exc"])), P(tsh(sums["run"]))])
        else:
            rows.append([Paragraph("<b>TOTAL</b>", S["cell"]), "", "", P(tsh(sums["wt"])), P(tsh(sums["tg"])),
                         P(tsh(sums["inc"])), P(f"{tp:.1f}%"), P(str(sums["lost_d"])), P(neg(sums["lost_a"])),
                         P(tsh(sums["debt"])), P(tsh(sums["pay"])), P(tsh(sums["exc"])), P(tsh(sums["run"]))])
    # weights: wider columns for percentages and amounts that wrap, so the numbers stay readable
    weights = []
    for h in head:
        if h == "Vehicle":
            weights.append(2.2)
        elif h in ("% Achieved",):
            weights.append(1.6)
        elif h in ("Loss Amount", "Running Debt", "Ending Debt", "Total Income"):
            weights.append(1.4)
        elif h == "Type":
            weights.append(0.9)
        elif h == "Working Days":
            weights.append(1.25)
        else:
            weights.append(1.15)
    unit = AVAIL / sum(weights)
    widths = [w * unit for w in weights]
    if vehicles:
        story.append(_table(rows, widths, total=True))
    else:
        story.append(Paragraph("Hakuna gari kwa kipindi hiki.", S["note"]))

    # --- Monthly breakdown (ranges longer than one month) -------------------
    if not single and report["series"]:
        mrows = [[Paragraph(h, S["head"]) for h in ["MONTH", "TARGET", "COLLECTED", "% ACHIEVED", "EXPENSES",
                                                     "PERSONAL", "PROFIT", "PROFIT %", "OUTSTANDING"]]]
        for r in report["series"]:
            y, mo = int(r["month"][:4]), int(r["month"][5:7])
            pp = pct(r["profit"], r["collected"])
            mrows.append([Paragraph(f"{MONTHS_SW[mo - 1]} {y}", S["cell"]),
                          Paragraph(tsh(r["target"]), S["cellr"]), Paragraph(tsh(r["collected"]), S["cellr"]),
                          Paragraph(f"<font color='{tone(pct(r['collected'], r['target'])).hexval().replace('0x', '#')}'><b>{pct(r['collected'], r['target']):.1f}%</b></font>", S["cellr"]),
                          Paragraph(tsh(r["expenses"]), S["cellr"]), Paragraph(tsh(r["personal"]), S["cellr"]),
                          Paragraph(neg(-r["profit"]) if r["profit"] < 0 else tsh(r["profit"]), S["cellr"]),
                          Paragraph(f"{pp:.1f}%", S["cellr"]), Paragraph(tsh(r["outstanding"]), S["cellr"])])
        mw = [AVAIL * x for x in (0.14, 0.11, 0.12, 0.10, 0.11, 0.10, 0.11, 0.09)]
        mw.append(AVAIL - sum(mw))
        story.append(KeepTogether([Paragraph("Monthly Breakdown", S["h2"]), _table(mrows, mw, total=False)]))

    # --- Monthly Expenses by Category -------------------------------------
    exp_rows = [("Service", t["service"]), ("Tairi (Tyres)", t["tyres"]), ("Bima (Insurance)", t["insurance"]),
                ("Malipo mengine ya gari (TRA, maegesho, faini)", t["other_payments"])]
    exp_rows += [(f"Matumizi binafsi: {c['label']}", c["amount"]) for c in report["personal_categories"] if c["amount"] > 0]
    exp_rows = [r for r in exp_rows if r[1] > 0]
    exp_total = sum(a for _, a in exp_rows)
    rows = [[Paragraph("EXPENSE CATEGORY", S["head"]), Paragraph("AMOUNT", S["head"]),
             Paragraph("PERCENTAGE", S["head"]), Paragraph("SHARE", S["head"])]]
    for name, amt in exp_rows:
        p = pct(amt, exp_total)
        rows.append([Paragraph(_safe_text(name), S["cell"]), Paragraph(tsh(amt), S["cellr"]),
                     Paragraph(f"{p:.1f}%", S["cellr"]), bar(120, p, INDIGO, 5)])
    rows.append([Paragraph("<b>TOTAL</b>", S["cell"]), Paragraph(f"<b>{tsh(exp_total)}</b>", S["cellr"]),
                 Paragraph("<b>100.0%</b>", S["cellr"]), ""])
    ew = [AVAIL * 0.46, AVAIL * 0.18, AVAIL * 0.14]
    ew.append(AVAIL - sum(ew))
    story.append(KeepTogether([Paragraph("Monthly Expenses by Category", S["h2"]),
                               _table(rows, ew, total=True)]))


    # --- Expenditure versus budget ------------------------------------------
    budget_table = _budget_comparison_table(report, AVAIL)
    if budget_table:
        story.append(Paragraph("Expenditure vs Budget", S["h2"]))
        story.append(Paragraph(
            "Jedwali linaonyesha bajeti iliyopangwa, fedha zilizolipwa, salio au kiasi kilichozidi, "
            "na asilimia ya bajeti iliyotumika. Bajeti na malipo vimejumlishwa kwa miezi yote iliyochaguliwa.",
            S["note"]))
        story.append(budget_table)
        story.append(Spacer(1, 8))
    elif not report.get("budget_comparison_available", True):
        story.append(Paragraph(
            "Ulinganisho wa bajeti unaonyeshwa kwenye ripoti ya magari yote pekee; hauonyeshwi kwa gari moja.",
            S["note"]))

    # --- Debt -----------------------------------------------------------------
    drows = [[Paragraph(h, S["head"]) for h in ["NEW DEBT", "DEBT PAYMENTS", "EXCESS", "ENDING DEBT", "DEBT AS % OF TARGET"]],
             [Paragraph(tsh(t["new_debt"]), S["cellr"]), Paragraph(tsh(t["debt_payments"]), S["cellr"]),
              Paragraph(tsh(t["excess"]), S["cellr"]), Paragraph(f"<b>{tsh(t['outstanding'])}</b>", S["cellr"]),
              Paragraph(f"{pct(t['outstanding'], t['target']):.1f}%", S["cellr"])]]
    story.append(KeepTogether([Paragraph("Debt Summary", S["h2"]), _table(drows, [AVAIL / 5] * 5)]))

    # --- Charts and analysis ---------------------------------------------------
    story.extend(chart_flowables(report, S, AVAIL, exp_rows))


    # --- Enterprise KPI performance (last section after graphs) ------------
    kpi_table = _enterprise_kpi_table(report.get("enterprise_kpis"), AVAIL)
    if kpi_table:
        story.append(Paragraph("Enterprise KPI Performance", S["h2"]))
        story.append(Paragraph(
            "KPI zinaonyesha thamani ya kipindi, ulinganisho na kipindi kilichotangulia, lengo lililowekwa na hali ya kipimo. "
            "Vipimo visivyo na data ya kutosha vinaoneshwa wazi badala ya kuhesabiwa kama sifuri.",
            S["note"]))
        story.append(kpi_table)
        story.append(Spacer(1, 8))

    # --- Notes -----------------------------------------------------------------
    story.append(Spacer(1, 10))
    story.append(Paragraph("<b>Maelezo ya mahesabu.</b> Target ni kiasi cha kila wiki kikizidishwa na idadi ya wiki za mwezi. "
                           "Imekusanywa ni malipo ya madereva yaliyoingizwa kama mapato, pamoja na ziada. "
                           "Matumizi ya gari ni service, matairi, bima na malipo mengine ya gari. Malipo ya deni hayahesabiwi "
                           "kama matumizi kwa sababu yanapunguza deni. Deni lililobaki linatoka kwenye injini ya deni.",
                           S["note"]))
    story.append(Paragraph("Faida (net) = imekusanywa - matumizi ya gari - matumizi binafsi - hasara ya target.", S["note"]))

    on_page = partial(_header_footer, report=report)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()
