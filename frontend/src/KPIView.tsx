import { useEffect, useMemo, useState, type FormEvent } from "react";
import { tsh } from "./format";
import { createEnterpriseKPITarget, getEnterpriseKPIs, type EnterpriseKPIResponse, type EnterpriseKPIMetric, type ReportV3 } from "./reportApi";
import "./kpi-view.css";
import AppDialog from "./AppDialog";

type Props = { data: ReportV3; previous: ReportV3 | null; period: string };
type DataView = "performance" | "readiness";

const HIDDEN_KPI_CODES = new Set([
  "vehicle_utilization",
  "preventive_maintenance_compliance",
  "debt_aging",
  "driver_target_achievement",
  "driver_collection_compliance",
  "fleet_growth_rate",
]);

const visibleKPIResponse = (response: EnterpriseKPIResponse): EnterpriseKPIResponse => {
  const metrics = response.metrics.filter((metric) => !HIDDEN_KPI_CODES.has(metric.code));
  return {
    ...response,
    metrics,
    total: metrics.length,
    available: metrics.filter((metric) => metric.data_status === "available").length,
  };
};

const DATA_GUIDE: Record<string, { needed: string; source: string; owner: string; next: string }> = {
  vehicle_utilization: { needed: "Rejesho la siku ambazo chombo kilifanya kazi na Day Loss za siku ambazo hakikufanya kazi.", source: "Collection + Day Loss", owner: "Owner / Manager", next: "Hifadhi rejesho kwa siku zilizofanya kazi na rekodi Day Loss kwa siku zilizopotea; siku zisizo na rekodi hazitachukuliwa moja kwa moja kuwa siku za kutofanya kazi." },
  driver_reliability: { needed: "Matukio ya dereva yenye ushahidi na uthibitisho wa Owner / Manager.", source: "Driver Reliability", owner: "Owner / Manager", next: "Rekodi tukio lenye ushahidi na lithibitishe; matukio pending au rejected hayaathiri KPI." },
  operating_cash_flow: { needed: "Makusanyo na matumizi yaliyorekodiwa katika kipindi.", source: "Collection + Expenditure", owner: "Owner / Manager", next: "Hakikisha makusanyo na matumizi yote ya kipindi yameingizwa; hakuna fomu mpya inayohitajika." },
  debt_collection_efficiency: { needed: "Deni la mwanzo, madeni mapya na malipo yaliyofanyika katika kipindi.", source: "Madeni Yangu", owner: "Owner / Manager", next: "Hakikisha kila deni na kila malipo yake vimehifadhiwa kwenye Madeni Yangu." },
  outstanding_debt_ratio: { needed: "Salio la deni mwisho wa kipindi, deni la mwanzo na madeni mapya.", source: "Madeni Yangu", owner: "Owner / Manager", next: "Sasisha madeni na malipo yake kwenye rekodi zilizopo." },
  debt_aging: { needed: "Tarehe ya kila deni, salio lililobaki na malipo yaliyofanyika.", source: "Madeni Yangu", owner: "Owner / Manager", next: "Hakikisha madeni na malipo yake yamehifadhiwa kwa tarehe sahihi." },
  driver_collection_compliance: { needed: "Muda ambao rejesho lilitakiwa kukabidhiwa na muda halisi wa kupokelewa/kuthibitishwa.", source: "Rejesho la kila siku", owner: "Driver anakabidhi; Owner / Manager anathibitisha", next: "Kuongeza muda wa makabidhiano kwenye rekodi iliyopo ya rejesho." },
  late_payment_rate: { needed: "Deadline ya rejesho kwa siku na timestamp ya kupokelewa/kuthibitishwa.", source: "Rejesho la kila siku", owner: "Owner / Manager", next: "Kuweka kanuni ya muda wa mwisho wa kukabidhi rejesho kabla ya kuhesabu kuchelewa." },
  debt_to_asset_ratio: { needed: "Jumla ya thamani ya sokoni ya magari yote na salio la madeni yaliyobaki.", source: "Vehicle market_value + Madeni Yangu", owner: "Owner", next: "Jaza thamani ya sokoni kwa kila gari na hakikisha madeni yote yameingizwa." },
  profit_to_debt_coverage: { needed: "Faida ya mwezi na salio la madeni yenye tarehe ya kulipa ndani ya mwezi.", source: "Profit report + Madeni Yangu", owner: "Owner", next: "Hakikisha madeni yanayodaiwa yana tarehe sahihi ya mwisho wa kulipa." },
  return_on_investment: { needed: "Faida ya kipindi, thamani za sokoni za magari na faida iliyokusanywa hadi mwisho wa kipindi.", source: "Profit reports + Vehicle market_value", owner: "Owner", next: "Jaza thamani ya sokoni kwa kila gari na hakikisha rekodi za nyuma za faida zipo." },
  fleet_growth_rate: { needed: "Tarehe ya gari kuingia kwenye fleet na tarehe ya kuondolewa, inapohusika.", source: "Vehicle records", owner: "Owner / Manager", next: "Kuongeza tarehe za kuanza na kumaliza matumizi ya gari kwenye biashara." },
};

const formatValue = (metric: EnterpriseKPIMetric) => {
  if (metric.value === null) return metric.status_label;
  if (metric.unit === "currency") return tsh(metric.value);
  if (metric.unit === "percent") return `${metric.value.toFixed(1)}%`;
  if (metric.unit === "ratio") return `${metric.value.toFixed(2)} : 1`;
  return "Haijaanza";
};

const formatPreviousValue = (metric: EnterpriseKPIMetric) => {
  if (metric.previous_value === null) return "Hakuna data ya kipindi kilichopita";
  if (metric.unit === "currency") return tsh(metric.previous_value);
  if (metric.unit === "percent") return `${metric.previous_value.toFixed(1)}%`;
  if (metric.unit === "ratio") return `${metric.previous_value.toFixed(2)} : 1`;
  return "Haijapimwa";
};

const formatDelta = (metric: EnterpriseKPIMetric) => {
  if (metric.change === null) return "Hakuna ulinganisho wa kipindi kilichopita";
  const sign = metric.change > 0 ? "+" : "";
  const improved = metric.direction === "higher"
    ? metric.change > 0
    : metric.direction === "lower"
      ? metric.change < 0
      : metric.direction === "lower_abs"
        ? metric.value !== null && metric.previous_value !== null && Math.abs(metric.value) < Math.abs(metric.previous_value)
        : null;
  const trend = improved === null ? "" : improved ? " · Mwelekeo mzuri" : metric.change === 0 ? " · Hakuna mabadiliko" : " · Mwelekeo unahitaji uangalizi";
  if (metric.unit === "percent") return `${sign}${metric.change.toFixed(1)} pointi za asilimia dhidi ya kipindi kilichopita${trend}`;
  if (metric.unit === "ratio") return `${sign}${metric.change.toFixed(2)} dhidi ya kipindi kilichopita${trend}`;
  if (metric.unit === "currency") return `${sign}${tsh(metric.change)} dhidi ya kipindi kilichopita${trend}`;
  return "Mabadiliko hayajapimwa";
};


const formatMetricNumber = (metric: EnterpriseKPIMetric, value: number) => {
  if (metric.unit === "currency") return tsh(value);
  if (metric.unit === "percent") return value.toFixed(1) + "%";
  if (metric.unit === "ratio") return value.toFixed(2) + " : 1";
  return value.toFixed(1);
};

const getMetricMeaning = (metric: EnterpriseKPIMetric) => {
  const value = metric.value;
  if (value === null) return metric.meaning;
  switch (metric.code) {
    case "budget_variance":
      return value > 0 ? "Matumizi yamezidi bajeti kwa " + Math.abs(value).toFixed(1) + "%."
        : value < 0 ? "Matumizi yako chini ya bajeti kwa " + Math.abs(value).toFixed(1) + "%."
        : "Matumizi yako sawa kabisa na bajeti.";
    case "operating_cash_flow":
      return value >= 0 ? "Baada ya matumizi yaliyolipwa, biashara imebakiwa na " + tsh(value) + "."
        : "Matumizi yaliyolipwa yamezidi makusanyo kwa " + tsh(Math.abs(value)) + ".";
    case "vehicle_availability":
      return "Kati ya siku 100 za kazi zilizopangwa, chombo kilikuwa tayari kwa wastani wa siku " + value.toFixed(1) + ".";
    case "downtime_rate":
      return "Kati ya siku 100 za kazi zilizopangwa, siku " + value.toFixed(1) + " zilipotea kutokana na Day Loss.";
    case "maintenance_cost_per_vehicle":
      return "Kila chombo kimetumia wastani wa " + tsh(value) + " kwa service na matairi katika kipindi hiki.";
    case "collection_rate":
      return "Kwa kila TSh 100 ya lengo la makusanyo, biashara imekusanya TSh " + value.toFixed(1) + ".";
    case "revenue_per_vehicle":
      return "Kila chombo kimekusanya wastani wa " + tsh(value) + " katika kipindi hiki.";
    case "debt_collection_efficiency":
      return "Kwa kila TSh 100 ya deni la mwanzo pamoja na madeni mapya, TSh " + value.toFixed(1) + " zimelipwa.";
    case "outstanding_debt_ratio":
      return "Kwa kila TSh 100 ya deni la mwanzo pamoja na madeni mapya, TSh " + value.toFixed(1) + " bado hazijalipwa.";
    case "late_payment_rate":
      return "Kati ya marejesho 100 yaliyofikia muda wa kulipa, " + value.toFixed(1) + " yalichelewa.";
    case "driver_reliability":
      return "Kati ya siku 100 za kazi za dereva, siku " + value.toFixed(1) + " hazikuwa na tukio lililothibitishwa.";
    case "debt_to_asset_ratio":
      return "Kwa kila TSh 100 ya thamani ya magari, biashara ina TSh " + value.toFixed(1) + " za madeni yaliyobaki.";
    case "profit_to_debt_coverage":
      return "Kwa kila TSh 100 ya madeni yaliyofikia muda wa kulipwa, faida ya kipindi ni TSh " + value.toFixed(1) + ".";
    case "return_on_investment":
      return "Kwa kila TSh 100 ya uwekezaji, biashara imezalisha faida ya TSh " + value.toFixed(1) + " katika kipindi hiki.";
    default:
      return metric.meaning;
  }
};

function MetricCard({ metric }: { metric: EnterpriseKPIMetric }) {
  const improved = metric.change === null ? null : metric.direction === "higher"
    ? metric.change > 0
    : metric.direction === "lower"
      ? metric.change < 0
      : metric.direction === "lower_abs"
        ? Math.abs(metric.value ?? 0) < Math.abs(metric.previous_value ?? 0)
        : null;
  const trendClass = metric.change === null || metric.change === 0 ? "neutral" : improved ? "improved" : "declined";
  const trendArrow = metric.change === null || metric.change === 0 ? "→" : improved ? "↑" : "↓";

  return (
    <article className={"kpi-card kpi-" + metric.status}>
      <div className="kpi-card-top">
        <h3>{metric.title}</h3>
        <span className="kpi-status">{metric.status_label}</span>
      </div>
      {metric.data_status === "available" ? (
        <>
          <div className="kpi-quick-values">
            <div className="current"><span>Sasa</span><b>{formatValue(metric)}</b></div>
            <div><span>Kipindi kilichopita</span><b>{formatPreviousValue(metric)}</b></div>
            <div><span>Lengo</span><b>{metric.target === null ? "Halijawekwa" : formatMetricNumber(metric, metric.target)}</b></div>
          </div>
          <p className="kpi-meaning"><b>Maana:</b> {getMetricMeaning(metric)}</p>
          {metric.change !== null && metric.previous_value !== null && (
            <p className={"kpi-trend " + trendClass}>
              <span className="kpi-trend-arrow" aria-hidden="true">{trendArrow}</span>
              {metric.change === 0 ? "Haijabadilika" : "Ime" + (metric.change > 0 ? "panda" : "shuka") + " kwa " + formatMetricNumber(metric, Math.abs(metric.change)) + " dhidi ya kipindi kilichopita."}
            </p>
          )}
          {metric.impact && <p className="kpi-reason"><b>Ufafanuzi:</b> {metric.impact}</p>}
          {metric.action && <p className="kpi-advice"><b>Ushauri:</b> {metric.action}</p>}
        </>
      ) : (
        <div className="kpi-unavailable">
          <p>{metric.impact || "Kipimo hiki bado hakiwezi kuhesabiwa kwa usahihi."}</p>
          {metric.action && <p><b>Kinachohitajika:</b> {metric.action}</p>}
        </div>
      )}
    </article>
  );
}

function ReadinessCenter({ metrics }: { metrics: EnterpriseKPIMetric[] }) {
  const ready = metrics.filter((metric) => metric.data_status === "available");
  const incomplete = metrics.filter((metric) => metric.data_status === "insufficient");
  const notStarted = metrics.filter((metric) => metric.data_status === "not_started");
  const notApplicable = metrics.filter((metric) => metric.data_status === "not_applicable");
  const needsAttention = [...incomplete, ...notStarted];

  return (
    <section className="kpi-readiness" aria-label="KPI data readiness center">
      <div className="kpi-readiness-intro">
        <div>
          <span className="kpi-eyebrow">DATA READINESS</span>
          <h3>Kituo cha utayari wa taarifa</h3>
          <p>Hali inatokana na data iliyopo kwenye mfumo kwa kipindi ulichochagua. KPI isiyo na data haitahesabiwa kama sifuri.</p>
        </div>
      </div>
      <div className="kpi-readiness-summary">
        <div><span>Tayari kuhesabiwa</span><b>{ready.length} / {metrics.length - notApplicable.length}</b></div>
        <div><span>Taarifa hazijakamilika</span><b>{incomplete.length}</b></div>
        <div><span>Bado haijaanza</span><b>{notStarted.length}</b></div>
        <div><span>Haitumiki kipindi hiki</span><b>{notApplicable.length}</b></div>
      </div>
      {needsAttention.length === 0 ? (
        <p className="kpi-readiness-empty">{notApplicable.length ? "Hakuna KPI inayosubiri taarifa; baadhi hazitumiki kwenye kipindi hiki." : "Taarifa za KPI zote kwenye kipindi hiki zinatosha kuhesabiwa."}</p>
      ) : (
        <div className="kpi-readiness-list">
          {needsAttention.map((metric) => {
            const guide = DATA_GUIDE[metric.code];
            return (
              <article className="kpi-readiness-item" key={metric.code}>
                <div className="kpi-readiness-item-top">
                  <div><h4>{metric.title}</h4><span>{metric.category}</span></div>
                  <span className={`kpi-status kpi-readiness-${metric.data_status}`}>{metric.status_label}</span>
                </div>
                <p>{metric.impact || metric.meaning}</p>
                <dl>
                  <div><dt>Taarifa inayohitajika</dt><dd>{guide?.needed || metric.action || "Kagua rekodi za kipindi na ukamilishe taarifa zinazokosekana."}</dd></div>
                  <div><dt>Sehemu ya mfumo</dt><dd>{guide?.source || "Rekodi za uendeshaji zilizopo"}</dd></div>
                  <div><dt>Anayehusika</dt><dd>{guide?.owner || "Owner / Manager"}</dd></div>
                  <div><dt>Hatua inayofuata</dt><dd>{guide?.next || "Kagua rekodi zilizopo; ikiwa bado hazitoshi, tutabainisha hitaji kabla ya kuongeza fomu."}</dd></div>
                </dl>
              </article>
            );
          })}
        </div>
      )}
      {notApplicable.length > 0 && <p className="kpi-readiness-note">KPI {notApplicable.map((metric) => metric.title).join(", ")} hazitumiki kwenye kipindi hiki kwa sababu hakuna shughuli ya kupima; hii si taarifa iliyopotea.</p>}
      <p className="kpi-readiness-note">Kituo hiki kinaelekeza mahitaji ya data; hakibadilishi rekodi zilizopo wala kuunda madeni, matumizi au makusanyo mapya. Fomu mpya zitaongezwa baada ya kuthibitisha kuwa data haipo kwenye sehemu nyingine.</p>
    </section>
  );
}

export default function KPIView({ data, period }: Props) {
  const [result, setResult] = useState<EnterpriseKPIResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedKpi, setSelectedKpi] = useState("");
  const [targetValue, setTargetValue] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(`${data.from}-01`);
  const [savingTarget, setSavingTarget] = useState(false);
  const [targetMessage, setTargetMessage] = useState("");
  const [activeView, setActiveView] = useState<DataView>("performance");
  const [targetDialogOpen, setTargetDialogOpen] = useState(false);

  useEffect(() => {
    setEffectiveFrom(`${data.from}-01`);
  }, [data.from]);

  useEffect(() => {
    if (result?.metrics.length && !selectedKpi) setSelectedKpi(result.metrics[0].code);
  }, [result, selectedKpi]);

  const saveTarget = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedKpi || !targetValue.trim() || !effectiveFrom) return;
    setSavingTarget(true);
    setTargetMessage("");
    try {
      await createEnterpriseKPITarget(selectedKpi, targetValue, effectiveFrom);
      const refreshed = await getEnterpriseKPIs(data.from, data.to, data.vehicle_id);
      setResult(visibleKPIResponse(refreshed));
      setTargetMessage("Lengo limehifadhiwa. Historia ya lengo la awali imehifadhiwa.");
      setTargetValue("");
    } catch (reason) {
      setTargetMessage((reason as Error).message || "Imeshindikana kuhifadhi lengo.");
    } finally {
      setSavingTarget(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError("");
    getEnterpriseKPIs(data.from, data.to, data.vehicle_id)
      .then((response) => { if (!ignore) setResult(visibleKPIResponse(response)); })
      .catch((reason: Error) => { if (!ignore) setError(reason.message || "Imeshindikana kupakia KPI."); })
      .finally(() => { if (!ignore) setLoading(false); });
    return () => { ignore = true; };
  }, [data]);

  const grouped = useMemo(() => {
    const groups = new Map<string, EnterpriseKPIMetric[]>();
    for (const metric of result?.metrics ?? []) {
      const rows = groups.get(metric.category) ?? [];
      rows.push(metric);
      groups.set(metric.category, rows);
    }
    return Array.from(groups.entries());
  }, [result]);

  const operatingSurplus = data.totals.collected - data.totals.expenses;

  return (
    <section className="kpi-view">
      <header className="kpi-intro">
        <div>
          <span className="kpi-eyebrow">ADYBAJAJI BUSINESS INTELLIGENCE</span>
          <h2>Enterprise KPI Performance Center</h2>
          <p>Enterprise KPIs za utendaji wa biashara kwa kipindi cha {period}.</p>
        </div>
        <span className="kpi-period">{period}</span>
      </header>
      <div className="kpi-summary">
        <div><span>Makusanyo</span><b>{tsh(data.totals.collected)}</b></div>
        <div><span>Ziada ya uendeshaji</span><b className={operatingSurplus >= 0 ? "positive" : "negative"}>{tsh(operatingSurplus)}</b></div>
        <div><span>KPI zinazopimika</span><b>{result ? `${result.available} / ${result.total}` : "—"}</b></div>
      </div>
      <div className="kpi-view-switch" role="tablist" aria-label="KPI views">
        <button type="button" role="tab" aria-selected={activeView === "performance"} className={activeView === "performance" ? "active" : ""} onClick={() => setActiveView("performance")}>Utendaji wa KPI</button>
        <button type="button" role="tab" aria-selected={activeView === "readiness"} className={activeView === "readiness" ? "active" : ""} onClick={() => setActiveView("readiness")}>Utayari wa Data</button>
      </div>
      {result && activeView === "performance" && (
        <button type="button" className="kpi-target-open" onClick={() => setTargetDialogOpen(true)}>Weka / Badili Lengo la KPI</button>
      )}
      {result && activeView === "performance" && targetDialogOpen && (
        <AppDialog title="Malengo ya biashara" onClose={() => setTargetDialogOpen(false)}>
        <form className="kpi-target-form" onSubmit={saveTarget}>
          <div className="kpi-target-heading">
            <b>Malengo ya biashara</b>
            <small>Weka kiwango unachotaka kufikia. Tarehe ya kuanza huhifadhi historia ya malengo.</small>
          </div>
          <label>
            KPI
            <select value={selectedKpi} onChange={(event) => setSelectedKpi(event.target.value)} required>
              {result.metrics.map((metric) => <option key={metric.code} value={metric.code}>{metric.title}</option>)}
            </select>
          </label>
          <label>
            Thamani ya lengo {result.metrics.find((metric) => metric.code === selectedKpi)?.unit === "currency" ? "(TSh)" : result.metrics.find((metric) => metric.code === selectedKpi)?.unit === "percent" ? "(%)" : ""}
            <input type="number" min="0" step="0.01" value={targetValue} onChange={(event) => setTargetValue(event.target.value)} placeholder="Mfano: 95" required />
          </label>
          <label>
            Lengo lianze tarehe
            <input type="date" value={effectiveFrom} onChange={(event) => setEffectiveFrom(event.target.value)} required />
          </label>
          <button type="submit" disabled={savingTarget || !selectedKpi || !targetValue.trim()}>
            {savingTarget ? "Inahifadhi..." : "Hifadhi lengo"}
          </button>
          {targetMessage && <p className="kpi-target-message" role="status">{targetMessage}</p>}
        </form>
        </AppDialog>
      )}
      {loading && <p className="kpi-loading" role="status">Inahesabu Enterprise KPIs...</p>}
      {error && <p className="kpi-error" role="alert">{error}</p>}
      {result && !loading && !error && (
        <>
          {activeView === "readiness" ? (
            <ReadinessCenter metrics={result.metrics} />
          ) : (
            <>
              <p className="kpi-footnote">{result.note} Ulinganisho: {result.previous_from} hadi {result.previous_to}.</p>
              <div className="kpi-health-legend" aria-label="Maana ya rangi za KPI">
                <span><i className="kpi-health-dot good" /> Kijani: Nzuri / lengo limefikiwa</span>
                <span><i className="kpi-health-dot poor" /> Nyekundu: Mbaya / lengo halijafikiwa</span>
                <span><i className="kpi-health-dot neutral" /> Kijivu: Hakuna benchmark ya kutosha</span>
              </div>
              {grouped.map(([category, metrics]) => (
                <section className="kpi-category" key={category}>
                  <h3>{category}</h3>
                  <div className="kpi-grid">
                    {metrics.map((metric) => <MetricCard key={metric.code} metric={metric} />)}
                  </div>
                </section>
              ))}
            </>
          )}
        </>
      )}
      <p className="kpi-footnote">Ziada ya uendeshaji ni makusanyo pungufu ya gharama za biashara zilizorekodiwa; si faida halisi ya mwisho ya kihasibu. Mafuta hayafuatiliwi. Deni la upungufu wa rejesho linatokana na debt engine iliyopo. KPI zisizo na data ya kutosha hazionyeshwi kama sifuri.</p>
    </section>
  );
}
