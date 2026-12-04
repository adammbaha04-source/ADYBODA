import { useEffect, useMemo, useState } from "react";
import { getInsights, getReportV3, type ReportV3 } from "./reportApi";
import { monthLabel, tsh } from "./format";
import "./smart-dashboard.css";

type WidgetId = "income" | "expenses" | "profit" | "debt" | "target" | "lostDays";
type Widget = { id: WidgetId; label: string; icon: string; tone: string; value: (r: ReportV3) => string; detail: string | ((r: ReportV3) => string) };

const WIDGETS: Widget[] = [
  { id: "income", label: "Mapato", icon: "↗", tone: "blue", value: r => tsh(r.totals.collected), detail: r => `Target: ${tsh(r.totals.target)}` },
  { id: "expenses", label: "Matumizi", icon: "↘", tone: "amber", value: r => tsh(r.totals.expenses + r.totals.personal), detail: r => `Biashara: ${tsh(r.totals.expenses)} · Binafsi: ${tsh(r.totals.personal)}` },
  { id: "profit", label: "Faida halisi", icon: "◆", tone: "green", value: r => tsh(r.totals.profit), detail: "Mapato ukiondoa gharama zilizorekodiwa" },
  { id: "debt", label: "Deni linalobaki", icon: "!", tone: "red", value: r => tsh(r.totals.outstanding), detail: "Jumla ya deni la fleet" },
  { id: "target", label: "Target achievement", icon: "%", tone: "violet", value: r => `${r.totals.target > 0 ? Math.round(r.totals.collected / r.totals.target * 100) : 0}%`, detail: r => `${tsh(r.totals.collected)} / ${tsh(r.totals.target)}` },
  { id: "lostDays", label: "Siku zilizopotea", icon: "◷", tone: "orange", value: r => String(r.totals.lost_days), detail: r => `Thamani ya hasara: ${tsh(r.totals.lost_amount)}` },
];
const DEFAULT_WIDGETS: WidgetId[] = ["income", "profit", "expenses", "debt", "target", "lostDays"];
const money = (n: number) => tsh(Number(n || 0));

export default function SmartDashboard({ month, userKey }: { month: string; userKey: string }) {
  const storageKey = `adybajaj_dashboard_widgets_v1_${userKey || "owner"}`;
  const [visible, setVisible] = useState<WidgetId[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
      return Array.isArray(saved) ? DEFAULT_WIDGETS.filter(id => saved.includes(id)) : DEFAULT_WIDGETS;
    } catch { return DEFAULT_WIDGETS; }
  });
  const [editing, setEditing] = useState(false);
  const [report, setReport] = useState<ReportV3 | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [insight, setInsight] = useState("");
  const [insightBusy, setInsightBusy] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setInsight("");
    getReportV3(month, month, "ALL")
      .then(data => { if (active) setReport(data); })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : "Imeshindikana kupata takwimu."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [month]);

  const signals = useMemo(() => {
    if (!report) return [];
    const t = report.totals;
    const rows: { tone: string; title: string; text: string }[] = [];
    const achievement = t.target > 0 ? t.collected / t.target * 100 : 0;
    if (t.target > 0) rows.push({
      tone: achievement >= 90 ? "good" : achievement >= 65 ? "warn" : "bad",
      title: achievement >= 90 ? "Target inaenda vizuri" : "Angalia utekelezaji wa target",
      text: `Umefikia ${achievement.toFixed(1)}% ya target ya mwezi.`
    });
    if (t.outstanding > 0) rows.push({ tone: "warn", title: "Kuna deni linalosubiri", text: `Deni linalobaki ni ${money(t.outstanding)}.` });
    if (t.lost_days > 0) rows.push({ tone: "bad", title: "Siku za kazi zimepotea", text: `${t.lost_days} siku zimepotea, zenye thamani ya ${money(t.lost_amount)}.` });
    const highestExpense = report.vehicles.reduce((best, v) => v.expenses > (best?.expenses ?? -1) ? v : best, report.vehicles[0]);
    if (highestExpense && highestExpense.expenses > 0) rows.push({ tone: "info", title: "Gari lenye gharama kubwa", text: `${highestExpense.name}: ${money(highestExpense.expenses)} za gharama za biashara.` });
    if (t.profit < 0) rows.push({ tone: "bad", title: "Faida iko chini ya sifuri", text: "Kagua mapato na gharama zilizorekodiwa kabla ya kuongeza matumizi." });
    if (!rows.length) rows.push({ tone: "info", title: "Taarifa za mwezi", text: "Endelea kurekodi mapato, matumizi na madeni ili kupata uchambuzi wenye maana." });
    return rows.slice(0, 4);
  }, [report]);

  function saveWidgets(next: WidgetId[]) {
    setVisible(next);
    try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* storage may be unavailable */ }
  }
  function toggleWidget(id: WidgetId) {
    saveWidgets(visible.includes(id) ? visible.filter(x => x !== id) : [...visible, id]);
  }
  function moveWidget(index: number, direction: -1 | 1) {
    const next = [...visible];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    saveWidgets(next);
  }
  async function runInsights() {
    if (!report || insightBusy) return;
    setInsightBusy(true);
    setInsight("");
    try { setInsight((await getInsights(report)).insights); }
    catch (err) { setInsight(err instanceof Error ? err.message : "Uchambuzi haukupatikana. Jaribu tena."); }
    finally { setInsightBusy(false); }
  }

  return (
    <section className="smart-dashboard">
      <header className="sd-head">
        <div>
          <span className="sd-eyebrow">ADYBAJAJ INTELLIGENCE</span>
          <h2>Business overview</h2>
          <p>{monthLabel(month)} · Muhtasari wa biashara yako</p>
        </div>
        <button type="button" className={editing ? "sd-edit active" : "sd-edit"} onClick={() => setEditing(v => !v)}>
          {editing ? "✓ Maliza" : "⚙ Panga"}
        </button>
      </header>

      {editing && (
        <div className="sd-customizer">
          <div className="sd-customizer-title"><b>Customize dashboard</b><span>Chagua na panga cards zako</span></div>
          {WIDGETS.map(widget => {
            const index = visible.indexOf(widget.id);
            return (
              <div className="sd-widget-option" key={widget.id}>
                <label><input type="checkbox" checked={index >= 0} onChange={() => toggleWidget(widget.id)} /><span>{widget.icon}</span>{widget.label}</label>
                {index >= 0 && <div className="sd-move"><button type="button" aria-label="Sogeza juu" disabled={index === 0} onClick={() => moveWidget(index, -1)}>↑</button><button type="button" aria-label="Sogeza chini" disabled={index === visible.length - 1} onClick={() => moveWidget(index, 1)}>↓</button></div>}
              </div>
            );
          })}
          <button type="button" className="sd-reset" onClick={() => saveWidgets(DEFAULT_WIDGETS)}>Rejesha mpangilio wa awali</button>
        </div>
      )}

      {loading && <div className="sd-loading"><i/><i/><i/></div>}
      {error && <p className="sd-error">{error}</p>}
      {!loading && report && (
        <>
          <div className="sd-kpis">
            {visible.map(id => {
              const widget = WIDGETS.find(item => item.id === id);
              if (!widget) return null;
              return <article className={`sd-kpi ${widget.tone}`} key={id}>
                <div className="sd-kpi-top"><span>{widget.label}</span><i>{widget.icon}</i></div>
                <strong>{widget.value(report)}</strong>
                <small>{typeof widget.detail === "function" ? widget.detail(report) : widget.detail}</small>
              </article>;
            })}
            {visible.length === 0 && <p className="sd-empty">Chagua angalau card moja kwenye Panga.</p>}
          </div>

          <div className="sd-insights">
            <div className="sd-insights-heading"><div><span className="sd-ai-mark">✦</span><div><b>Smart Insights</b><small>Uchambuzi wa data ya biashara yako</small></div></div><button type="button" onClick={runInsights} disabled={insightBusy}>{insightBusy ? "Inachambua..." : "Chambua kwa AI"}</button></div>
            <div className="sd-signal-list">
              {signals.map((item, index) => <div className={`sd-signal ${item.tone}`} key={index}><span className="sd-signal-dot"/><div><b>{item.title}</b><p>{item.text}</p></div></div>)}
            </div>
            {insight && <div className="sd-ai-result">{insight}</div>}
          </div>
        </>
      )}
    </section>
  );
}
