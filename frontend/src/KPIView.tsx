import { useEffect, useMemo, useState, type FormEvent } from "react";
import { tsh } from "./format";
import { createEnterpriseKPITarget, getEnterpriseKPIs, type EnterpriseKPIResponse, type EnterpriseKPIMetric, type ReportV3 } from "./reportApi";
import "./kpi-view.css";

type Props = { data: ReportV3; previous: ReportV3 | null; period: string };

const formatValue = (metric: EnterpriseKPIMetric) => {
  if (metric.value === null) return metric.status_label;
  if (metric.unit === "currency") return tsh(metric.value);
  if (metric.unit === "percent") return `${metric.value.toFixed(1)}%`;
  return "Haijaanza";
};

const formatPreviousValue = (metric: EnterpriseKPIMetric) => {
  if (metric.previous_value === null) return "Hakuna data ya kipindi kilichopita";
  if (metric.unit === "currency") return tsh(metric.previous_value);
  if (metric.unit === "percent") return `${metric.previous_value.toFixed(1)}%`;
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
  if (metric.unit === "currency") return `${sign}${tsh(metric.change)} dhidi ya kipindi kilichopita${trend}`;
  return "Mabadiliko hayajapimwa";
};

function MetricCard({ metric }: { metric: EnterpriseKPIMetric }) {
  return (
    <article className={`kpi-card kpi-${metric.status}`}>
      <div className="kpi-card-top">
        <h3>{metric.title}</h3>
        <span className="kpi-status">{metric.status_label}</span>
      </div>
      <strong className="kpi-value">{formatValue(metric)}</strong>
      <p className="kpi-meaning">{metric.meaning}</p>
      {metric.data_status === "available" ? (
        <div className="kpi-explain">
          <p><b>Kipindi kilichopita:</b> {formatPreviousValue(metric)} · <b>Mabadiliko:</b> {formatDelta(metric)}</p>
          {metric.target !== null && (
            <p><b>Lengo la biashara:</b> {metric.unit === "currency" ? tsh(metric.target) : `${metric.target.toFixed(1)}%`}
              {metric.target_gap !== null && <> · <b>Pengo:</b> {metric.target_gap > 0 ? "+" : ""}{metric.unit === "currency" ? tsh(metric.target_gap) : `${metric.target_gap.toFixed(1)} pointi`}</>}
            </p>
          )}
          {metric.impact && <p><b>Inaashiria:</b> {metric.impact}</p>}
          {metric.action && <p><b>Hatua:</b> {metric.action}</p>}
          <small className="kpi-detail"><b>Hesabu:</b> {metric.formula}</small>
        </div>
      ) : (
        <div className="kpi-explain">
          <p>{metric.impact || "Kipimo hiki bado hakiwezi kuhesabiwa kwa usahihi."}</p>
          {metric.action && <p><b>Kinachohitajika:</b> {metric.action}</p>}
          <small className="kpi-detail">{metric.formula}</small>
        </div>
      )}
    </article>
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
      setResult(refreshed);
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
      .then((response) => { if (!ignore) setResult(response); })
      .catch((reason: Error) => { if (!ignore) setError(reason.message || "Imeshindikana kupakia KPI."); })
      .finally(() => { if (!ignore) setLoading(false); });
    return () => { ignore = true; };
  }, [data.from, data.to, data.vehicle_id]);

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
          <p>Vipimo 30 vya utendaji wa biashara kwa kipindi cha {period}.</p>
        </div>
        <span className="kpi-period">{period}</span>
      </header>
      <div className="kpi-summary">
        <div><span>Makusanyo</span><b>{tsh(data.totals.collected)}</b></div>
        <div><span>Ziada ya uendeshaji</span><b className={operatingSurplus >= 0 ? "positive" : "negative"}>{tsh(operatingSurplus)}</b></div>
        <div><span>KPI zinazopimika</span><b>{result ? `${result.available} / ${result.total}` : "—"}</b></div>
      </div>
      {result && (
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
      )}
      {loading && <p className="kpi-loading" role="status">Inahesabu Enterprise KPIs...</p>}
      {error && <p className="kpi-error" role="alert">{error}</p>}
      {result && (
        <>
          <p className="kpi-footnote">{result.note} Ulinganisho: {result.previous_from} hadi {result.previous_to}.</p>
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
      <p className="kpi-footnote">Ziada ya uendeshaji ni makusanyo pungufu ya gharama za biashara zilizorekodiwa; si faida halisi ya mwisho ya kihasibu. Mafuta hayafuatiliwi. Deni la upungufu wa rejesho linatokana na debt engine iliyopo. KPI zisizo na data ya kutosha hazionyeshwi kama sifuri.</p>
    </section>
  );
}
