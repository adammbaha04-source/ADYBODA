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
      <div className="pb-row">
        <button type="button" className="pb-nav" aria-label={`Mwezi uliopita: ${monthText(previousMonth)}`} onClick={() => onMonth(previousMonth)}>‹</button>
        <label className="pb-month">
          <span className="pb-calendar">📅</span>
          <span className="pb-current">{monthText(month)}</span>
          <input type="month" value={month} aria-label="Chagua mwezi" onChange={(e) => e.target.value && onMonth(e.target.value)} />
        </label>
        <button type="button" className="pb-nav" aria-label={`Mwezi unaofuata: ${monthText(nextMonth)}`} onClick={() => onMonth(nextMonth)}>›</button>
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
/* Compact shared period selector used by the Vehicles dashboard (not VehicleDetail). */
.pb{margin:8px 0 12px;padding:12px 14px 13px;border:1px solid rgba(255,255,255,.12);border-radius:22px;color:#fff;background:linear-gradient(135deg,#102f59 0%,#173f73 55%,#12325f 100%);box-shadow:0 8px 18px rgba(16,43,80,.16);overflow:hidden}
.pb-row{display:grid;grid-template-columns:42px minmax(0,1fr) 42px;align-items:center;gap:8px}
.pb .pb-row>.pb-nav{display:flex!important;align-items:center;justify-content:center;width:42px!important;height:42px!important;min-height:42px!important;padding:0!important;border:1px solid rgba(255,255,255,.1)!important;border-radius:50%!important;color:#fff!important;background:rgba(255,255,255,.13)!important;box-shadow:none!important;font-size:27px!important;font-weight:600!important;line-height:1!important}
.pb .pb-row>.pb-nav:hover{transform:none;background:rgba(255,255,255,.2)!important}
.pb-month{position:relative;display:flex!important;flex-direction:row!important;align-items:center!important;justify-content:center!important;gap:7px!important;min-width:0;height:44px;margin:0!important;padding:5px 10px!important;border:0!important;border-radius:999px!important;color:#122f59!important;background:#fff!important;box-shadow:0 3px 9px rgba(4,20,45,.1);overflow:hidden}
.pb-calendar{font-size:20px;line-height:1}
.pb-current{font-size:clamp(14px,3.6vw,18px);font-weight:900;line-height:1.2;color:#122f59;white-space:nowrap}
.pb-month input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer}
.pb-seg{display:flex;gap:4px;margin-top:10px;padding:4px;border:1px solid rgba(255,255,255,.1);border-radius:999px;background:rgba(255,255,255,.13)}
.pb .pb-seg button{flex:1;min-height:42px;padding:7px 9px!important;border:0!important;border-radius:999px!important;font-size:15px!important;font-weight:900!important;color:#e7effb!important;background:transparent!important;box-shadow:none!important}
.pb .pb-seg button.on{color:#fff!important;background:linear-gradient(100deg,#ff7a18,#ff6508)!important;box-shadow:0 3px 8px rgba(255,105,15,.2)!important}
.pb-weeks{display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}
.pb .pb-weeks button{width:auto;min-height:32px;padding:6px 11px!important;border:1px solid rgba(255,255,255,.18)!important;border-radius:999px!important;font-size:12px!important;font-weight:800!important;color:#eaf4ff!important;background:rgba(255,255,255,.12)!important;box-shadow:none!important}
.pb .pb-weeks button.on{color:#12365d!important;background:#fde68a!important}
@media(max-width:520px){
 .pb{padding:11px 12px 12px;border-radius:20px}
 .pb-row{grid-template-columns:40px minmax(0,1fr) 40px;gap:7px}
 .pb .pb-row>.pb-nav{width:40px!important;height:40px!important;min-height:40px!important;font-size:25px!important}
 .pb-month{height:42px;gap:6px!important;padding:5px 8px!important}
 .pb-calendar{font-size:19px}
 .pb-current{font-size:clamp(14px,3.8vw,17px)}
 .pb-seg{margin-top:9px;padding:4px}
 .pb .pb-seg button{min-height:40px;font-size:14px!important}
}
@media(max-width:380px){
 .pb{padding:9px 10px 10px}
 .pb-row{grid-template-columns:36px minmax(0,1fr) 36px;gap:6px}
 .pb .pb-row>.pb-nav{width:36px!important;height:36px!important;min-height:36px!important;font-size:22px!important}
 .pb-month{height:38px;gap:4px!important;padding:4px 6px!important}
 .pb-calendar{font-size:17px}
 .pb-current{font-size:13px}
 .pb .pb-seg button{min-height:36px;font-size:13px!important}
}
`;
