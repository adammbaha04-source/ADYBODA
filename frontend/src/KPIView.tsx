import type { ReportV3 } from "./reportApi";
import { tsh } from "./format";
import "./kpi-view.css";

type Props = { data: ReportV3; previous: ReportV3 | null; period: string };

type Metric = {
  title: string;
  value: string;
  status: "good" | "watch" | "poor" | "neutral";
  statusLabel: string;
  meaning: string;
  impact: string;
  action: string;
  detail?: string;
};

const percent = (n: number) => `${Number.isFinite(n) ? n.toFixed(1) : "0.0"}%`;
const ratio = (a: number, b: number) => b > 0 ? (a / b) * 100 : 0;
const statusFor = (value: number, good: number, watch: number, higherIsBetter = true): Metric["status"] => {
  if (higherIsBetter) return value >= good ? "good" : value >= watch ? "watch" : "poor";
  return value <= good ? "good" : value <= watch ? "watch" : "poor";
};

function MetricCard({ metric }: { metric: Metric }) {
  return (
    <article className={`kpi-card kpi-${metric.status}`}>
      <div className="kpi-card-top">
        <h3>{metric.title}</h3>
        <span className="kpi-status">{metric.statusLabel}</span>
      </div>
      <strong className="kpi-value">{metric.value}</strong>
      <p className="kpi-meaning">{metric.meaning}</p>
      <div className="kpi-explain">
        <p><b>Inaashiria:</b> {metric.impact}</p>
        <p><b>Hatua:</b> {metric.action}</p>
      </div>
      {metric.detail && <small className="kpi-detail">{metric.detail}</small>}
    </article>
  );
}

export default function KPIView({ data, previous, period }: Props) {
  const t = data.totals;
  const p = previous?.totals;
  const operatingSurplus = t.collected - t.expenses;
  const margin = ratio(operatingSurplus, t.collected);
  const collection = ratio(t.collected, t.target);
  const expenseRatio = ratio(t.expenses, t.collected);
  const lostTargetRatio = ratio(t.lost_amount, t.theoretical_target);
  const utilization = ratio(t.working_days, t.theoretical_days);
  const outstandingRatio = ratio(t.outstanding, t.target);
  const revenueGrowth = p && p.collected > 0 ? ((t.collected - p.collected) / p.collected) * 100 : null;
  const previousOperatingSurplus = p ? p.collected - p.expenses : null;
  const profitGrowth = previousOperatingSurplus !== null && previousOperatingSurplus > 0 ? ((operatingSurplus - previousOperatingSurplus) / previousOperatingSurplus) * 100 : null;
  const metrics: Metric[] = [
    {
      title: "Operating Surplus Margin · Uwiano wa ziada ya uendeshaji",
      value: percent(margin),
      status: margin >= 25 ? "good" : margin >= 10 ? "watch" : "poor",
      statusLabel: margin >= 25 ? "Nzuri" : margin >= 10 ? "Inahitaji uangalizi" : "Inahitaji hatua",
      meaning: `Kwa kila TSh 100 ya mapato yaliyokusanywa, takribani TSh ${margin.toFixed(1)} zinabaki baada ya gharama za biashara zilizorekodiwa.`,
      impact: margin > 0 ? "Mapato yamezidi gharama za biashara zilizorekodiwa. Hiki ni kipimo cha uendeshaji kabla ya matumizi binafsi, kodi na riba." : "Gharama za biashara zilizorekodiwa zimefikia au kuzidi mapato; shughuli zinaweza kuwa zinaendesha kwa hasara.",
      action: margin >= 25 ? "Endelea kudhibiti gharama za biashara na kulinda ziada hii." : "Kagua service, matairi, bima, gharama nyingine na uwezo wa kuongeza makusanyo.",
      detail: "Hesabu: (makusanyo − gharama za biashara zilizorekodiwa) ÷ makusanyo × 100. Matumizi binafsi, kodi na riba hazijajumuishwa. Viwango vya rangi ni mwongozo wa ndani."
    },
    {
      title: "Collection Rate · Kiwango cha makusanyo",
      value: percent(collection),
      status: statusFor(collection, 95, 80),
      statusLabel: collection >= 95 ? "Nzuri" : collection >= 80 ? "Inahitaji uangalizi" : "Chini ya lengo",
      meaning: `Umekusanya ${collection.toFixed(1)}% ya lengo la makusanyo katika kipindi hiki.`,
      impact: `${tsh(Math.max(0, t.target - t.collected))} bado hazijafikiwa kutoka kwenye lengo la kipindi.`,
      action: collection >= 95 ? "Endelea kufuatilia makusanyo ya kila chombo." : "Chunguza vyombo au madereva walio chini ya lengo na siku zilizopotea.",
      detail: "Hesabu: makusanyo halisi ÷ lengo halisi × 100."
    },
    {
      title: "Operating Expense Ratio · Uwiano wa gharama",
      value: percent(expenseRatio),
      status: statusFor(expenseRatio, 50, 65, false),
      statusLabel: expenseRatio <= 50 ? "Udhibiti mzuri" : expenseRatio <= 65 ? "Inahitaji uangalizi" : "Gharama ni kubwa",
      meaning: `Kila TSh 100 ya mapato, takribani TSh ${expenseRatio.toFixed(1)} zimetumika kulipia gharama za biashara zilizorekodiwa.`,
      impact: "Uwiano mkubwa wa gharama unapunguza sehemu ya mapato inayobaki kama faida.",
      action: expenseRatio <= 50 ? "Endelea kufuatilia gharama bila kupunguza ubora wa huduma." : "Kagua matumizi ya service, matairi, bima na matumizi mengine.",
      detail: "Hesabu: gharama za biashara zilizorekodiwa ÷ makusanyo × 100. Matumizi binafsi ya mmiliki hayajajumuishwa."
    },
    {
      title: "Vehicle Utilization · Matumizi ya vyombo",
      value: percent(utilization),
      status: statusFor(utilization, 90, 75),
      statusLabel: utilization >= 90 ? "Matumizi mazuri" : utilization >= 75 ? "Wastani" : "Matumizi madogo",
      meaning: `Vyombo vilifanya kazi kwa ${utilization.toFixed(1)}% ya siku za kazi zilizotarajiwa.`,
      impact: `${t.theoretical_days - t.working_days} siku za kazi hazikutumika katika hesabu ya kipindi hiki.`,
      action: utilization >= 90 ? "Dumisha ratiba ya kazi na matengenezo ya kinga." : "Chunguza sababu za kusimama kwa vyombo na panga matengenezo mapema.",
      detail: "Hesabu: siku za kazi ÷ siku za kazi zilizotarajiwa × 100."
    },
    {
      title: "Target Loss Ratio · Uwiano wa upotevu wa lengo",
      value: percent(lostTargetRatio),
      status: statusFor(lostTargetRatio, 5, 15, false),
      statusLabel: lostTargetRatio <= 5 ? "Chini" : lostTargetRatio <= 15 ? "Inahitaji uangalizi" : "Juu",
      meaning: `${lostTargetRatio.toFixed(1)}% ya lengo la kinadharia imepotea kutokana na siku zilizopotea.`,
      impact: `Thamani ya lengo iliyopotea ni ${tsh(t.lost_amount)}.`,
      action: lostTargetRatio <= 5 ? "Endelea kupunguza siku ambazo vyombo havifanyi kazi." : "Tambua chanzo cha siku zilizopotea na punguza muda wa kutengeneza chombo.",
      detail: "Hesabu: thamani ya lengo iliyopotea ÷ lengo la kinadharia × 100."
    },
    {
      title: "Outstanding Debt Ratio · Uwiano wa deni lililobaki",
      value: percent(outstandingRatio),
      status: statusFor(outstandingRatio, 5, 15, false),
      statusLabel: outstandingRatio <= 5 ? "Deni dogo" : outstandingRatio <= 15 ? "Inahitaji uangalizi" : "Deni kubwa",
      meaning: `Deni lililobaki ni ${outstandingRatio.toFixed(1)}% ya lengo la makusanyo la kipindi.`,
      impact: `Kiasi cha deni lililobaki ni ${tsh(t.outstanding)}.`,
      action: outstandingRatio <= 5 ? "Endelea kufanya ufuatiliaji wa malipo." : "Pitia madeni yaliyochelewa na weka mpango wa kuyakusanya.",
      detail: "Hesabu: deni lililobaki ÷ lengo la kipindi × 100."
    },
    {
      title: "Revenue Growth · Ukuaji wa mapato",
      value: revenueGrowth === null ? "—" : `${revenueGrowth >= 0 ? "+" : ""}${percent(revenueGrowth)}`,
      status: revenueGrowth === null ? "neutral" : revenueGrowth >= 0 ? "good" : "poor",
      statusLabel: revenueGrowth === null ? "Taarifa hazitoshi" : revenueGrowth >= 0 ? "Imeongezeka" : "Imepungua",
      meaning: revenueGrowth === null ? "Hakuna taarifa za kipindi kilichopita zinazotosha kufanya ulinganisho." : `Mapato ${revenueGrowth >= 0 ? "yameongezeka" : "yamepungua"} kwa ${Math.abs(revenueGrowth).toFixed(1)}% dhidi ya kipindi kilichopita.`,
      impact: revenueGrowth === null ? "Ukuaji hauwezi kuthibitishwa bila kipindi cha kulinganisha." : `Mapato ya sasa ni ${tsh(t.collected)}; kipindi kilichopita yalikuwa ${tsh(p?.collected ?? 0)}.`,
      action: revenueGrowth === null ? "Chagua kipindi chenye rekodi za awali ili kupata mwenendo." : revenueGrowth >= 0 ? "Chunguza kilichochangia ukuaji na udumishe matokeo." : "Chunguza kupungua kwa makusanyo, siku za kazi na idadi ya vyombo vinavyofanya kazi."
    },
    {
      title: "Profit Growth · Ukuaji wa faida",
      value: profitGrowth === null ? "—" : `${profitGrowth >= 0 ? "+" : ""}${percent(profitGrowth)}`,
      status: profitGrowth === null ? "neutral" : profitGrowth >= 0 ? "good" : "poor",
      statusLabel: profitGrowth === null ? "Taarifa hazitoshi" : profitGrowth >= 0 ? "Imeongezeka" : "Imepungua",
      meaning: profitGrowth === null ? "Hakuna ziada chanya ya uendeshaji katika kipindi kilichopita inayofaa kwa ulinganisho wa ukuaji." : `Ziada ya uendeshaji ${profitGrowth >= 0 ? "imeongezeka" : "imepungua"} kwa ${Math.abs(profitGrowth).toFixed(1)}% dhidi ya kipindi kilichopita.`,
      impact: profitGrowth === null ? "Ukuaji hauwezi kuthibitishwa kwa sababu kipindi kilichopita hakikuwa na ziada chanya ya uendeshaji." : `Ziada ya sasa ni ${tsh(operatingSurplus)}; kipindi kilichopita ilikuwa ${tsh(previousOperatingSurplus ?? 0)}.`,
      action: profitGrowth === null ? "Linganisha vipindi vyenye ziada chanya na rekodi kamili za mapato na gharama." : profitGrowth >= 0 ? "Linda vyanzo vya mapato na dhibiti gharama." : "Chunguza kama gharama zimeongezeka au makusanyo yameshuka."
    }
  ];

  return (
    <section className="kpi-view">
      <header className="kpi-intro">
        <div>
          <span className="kpi-eyebrow">ADYBAJAJI BUSINESS INTELLIGENCE</span>
          <h2>KPI Performance Center</h2>
          <p>Ufafanuzi wa matokeo ya biashara kwa kipindi cha {period}.</p>
        </div>
        <span className="kpi-period">{period}</span>
      </header>
      <div className="kpi-summary">
        <div><span>Mapato</span><b>{tsh(t.collected)}</b></div>
        <div><span>Ziada ya uendeshaji</span><b className={operatingSurplus >= 0 ? "positive" : "negative"}>{tsh(operatingSurplus)}</b></div>
        <div><span>Vyombo vilivyo kwenye ripoti</span><b>{data.vehicles.length}</b></div>
      </div>
      <div className="kpi-grid">
        {metrics.map((metric) => <MetricCard key={metric.title} metric={metric} />)}
      </div>
      <p className="kpi-footnote">“Ziada ya uendeshaji” hapa ni makusanyo pungufu ya gharama za biashara zilizorekodiwa; si faida halisi ya mwisho ya kihasibu. Haijumuishi matumizi binafsi, kodi, riba wala uchakavu. Tathmini za rangi ni mwongozo wa ndani, si wastani rasmi wa sekta. KPI zisizo na data ya kutosha hazikadiriwi.</p>
    </section>
  );
}
