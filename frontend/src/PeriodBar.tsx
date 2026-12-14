const MONTHS_SW = ["Januari", "Februari", "Machi", "Aprili", "Mei", "Juni", "Julai", "Agosti", "Septemba", "Oktoba", "Novemba", "Desemba"];

function monthText(m: string): string {
  const [y, mo] = m.split("-");
  const i = Number(mo) - 1;
  return i >= 0 && i <= 11 ? `${MONTHS_SW[i]} ${y}` : m;
}

function shift(m: string, d: number): string {
  const [y, mo] = m.split("-").map(Number);
  const dt = new Date(y, mo - 1 + d, 1);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
}

type Props = {
  month: string;
  onMonth: (m: string) => void;
  showWeek: boolean;
  mode: "month" | "week";
  onMode: (m: "month" | "week") => void;
  week: number;
  weeks: number[];
  onWeek: (w: number) => void;
};

// The ONE period bar of the app: month with arrows, and (only where it is used) Mwezi/Wiki + week chips.
export default function PeriodBar({ month, onMonth, showWeek, mode, onMode, week, weeks, onWeek }: Props) {
  const previousMonth = shift(month, -1);
  const nextMonth = shift(month, 1);
  return (
    <section className="pb">
      <style>{CSS}</style>
      <div className="pb-heading">
        <span className="pb-kicker">RUDIA MWEZI</span>
        <span className="pb-caption">Chagua kipindi cha taarifa</span>
      </div>
      <div className="pb-row">
        <button type="button" className="pb-nav pb-prev" aria-label={`Mwezi uliopita: ${monthText(previousMonth)}`} onClick={() => onMonth(previousMonth)}>
          <span className="pb-arrow">‹</span><span className="pb-nav-label">{monthText(previousMonth)}</span>
        </button>
        <label className="pb-month">
          <span className="pb-calendar">▦</span>
          <span className="pb-current">{monthText(month)}</span>
          <span className="pb-change">BADILI</span>
          <input type="month" value={month} aria-label="Chagua mwezi" onChange={(e) => e.target.value && onMonth(e.target.value)} />
        </label>
        <button type="button" className="pb-nav pb-next" aria-label={`Mwezi unaofuata: ${monthText(nextMonth)}`} onClick={() => onMonth(nextMonth)}>
          <span className="pb-nav-label">{monthText(nextMonth)}</span><span className="pb-arrow">›</span>
        </button>
      </div>
      {showWeek && (
        <>
          <div className="pb-seg">
            <button type="button" className={mode === "month" ? "on" : ""} onClick={() => onMode("month")}>Mwezi</button>
            <button type="button" className={mode === "week" ? "on" : ""} onClick={() => onMode("week")}>Wiki</button>
          </div>
          {mode === "week" && (
            <div className="pb-weeks">
              {weeks.map((w) => (
                <button type="button" key={w} className={week === w ? "on" : ""} onClick={() => onWeek(w)}>Wiki {w}</button>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}

const CSS = `
.pb{margin:10px 0 16px;padding:15px;border:1px solid rgba(255,255,255,.16);border-radius:24px;color:#fff;background:linear-gradient(125deg,#102b50 0%,#174b78 58%,#087f86 100%);box-shadow:0 12px 28px rgba(16,43,80,.22);overflow:hidden}
.pb-heading{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin:0 3px 12px}
.pb-kicker{font-size:10px;font-weight:900;letter-spacing:.16em;color:#67e8d2}
.pb-caption{font-size:11px;font-weight:600;color:#d9e8f5}
.pb-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.45fr) minmax(0,1fr);align-items:stretch;gap:8px}
.pb .pb-row>.pb-nav{display:flex!important;align-items:center;justify-content:center;gap:5px;min-width:0;min-height:58px;height:auto;padding:8px 6px!important;border:1px solid rgba(255,255,255,.22)!important;border-radius:16px!important;color:#eaf4ff!important;background:rgba(255,255,255,.12)!important;box-shadow:none!important;font-size:12px!important;font-weight:800!important;line-height:1.2}
.pb .pb-row>.pb-nav:hover{transform:none;background:rgba(255,255,255,.2)!important}
.pb-arrow{flex:none;font-size:25px;line-height:1;color:#fff}
.pb-nav-label{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pb-month{position:relative;display:flex!important;flex-direction:column!important;align-items:center!important;justify-content:center!important;gap:1px!important;min-width:0;height:58px;margin:0!important;padding:5px 4px!important;border:1px solid #fff;border-radius:16px!important;color:#12365d!important;background:#fff!important;box-shadow:0 5px 14px rgba(4,20,45,.15);overflow:hidden}
.pb-calendar{font-size:13px;line-height:1;color:#0d9488}
.pb-current{font-size:clamp(12px,3.5vw,16px);font-weight:900;line-height:1.25;color:#12365d;white-space:nowrap}
.pb-change{font-size:8px;font-weight:900;letter-spacing:.13em;color:#0d9488}
.pb-month input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer}
.pb-seg{display:flex;gap:5px;margin-top:12px;padding:4px;border:1px solid rgba(255,255,255,.14);border-radius:999px;background:rgba(5,24,48,.25)}
.pb .pb-seg button{flex:1;min-height:38px;padding:8px 10px!important;border:0!important;border-radius:999px!important;font-size:13px!important;font-weight:800!important;color:#e2edf8!important;background:transparent!important;box-shadow:none!important}
.pb .pb-seg button.on{color:#12365d!important;background:#fff!important;box-shadow:0 3px 10px rgba(0,0,0,.14)!important}
.pb-weeks{display:flex;flex-wrap:wrap;gap:7px;margin-top:10px}
.pb .pb-weeks button{width:auto;min-height:34px;padding:7px 12px!important;border:1px solid rgba(255,255,255,.18)!important;border-radius:999px!important;font-size:12px!important;font-weight:800!important;color:#eaf4ff!important;background:rgba(255,255,255,.12)!important;box-shadow:none!important}
.pb .pb-weeks button.on{color:#12365d!important;background:#fde68a!important}
@media(max-width:420px){.pb{padding:12px;border-radius:20px}.pb-row{grid-template-columns:minmax(0,.9fr) minmax(0,1.35fr) minmax(0,.9fr);gap:6px}.pb .pb-row>.pb-nav{min-height:54px;padding:6px 3px!important;font-size:10px!important}.pb-arrow{font-size:22px}.pb-month{height:54px}.pb-current{font-size:12px}.pb-nav-label{font-size:10px}.pb-caption{font-size:10px}}
`;
