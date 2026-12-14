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
.pb{margin:10px 0 16px;padding:22px 24px 20px;border:1px solid rgba(255,255,255,.12);border-radius:28px;color:#fff;background:linear-gradient(135deg,#102f59 0%,#173f73 55%,#12325f 100%);box-shadow:0 12px 28px rgba(16,43,80,.2);overflow:hidden}
.pb-row{display:grid;grid-template-columns:72px minmax(0,1fr) 72px;align-items:center;gap:14px}
.pb .pb-row>.pb-nav{display:flex!important;align-items:center;justify-content:center;width:72px!important;height:80px!important;min-height:0!important;padding:0!important;border:1px solid rgba(255,255,255,.08)!important;border-radius:50%!important;color:#fff!important;background:rgba(255,255,255,.13)!important;box-shadow:none!important;font-size:40px!important;font-weight:500!important;line-height:1!important}
.pb .pb-row>.pb-nav:hover{transform:none;background:rgba(255,255,255,.2)!important}
.pb-month{position:relative;display:flex!important;flex-direction:row!important;align-items:center!important;justify-content:center!important;gap:10px!important;min-width:0;height:80px;margin:0!important;padding:8px 12px!important;border:0!important;border-radius:999px!important;color:#122f59!important;background:#fff!important;box-shadow:0 5px 14px rgba(4,20,45,.12);overflow:hidden}
.pb-calendar{font-size:30px;line-height:1}
.pb-current{font-size:clamp(17px,4vw,25px);font-weight:900;line-height:1.2;color:#122f59;white-space:nowrap}
.pb-month input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;opacity:0;cursor:pointer}
.pb-seg{display:flex;gap:5px;margin-top:18px;padding:7px;border:1px solid rgba(255,255,255,.1);border-radius:999px;background:rgba(255,255,255,.13)}
.pb .pb-seg button{flex:1;min-height:70px;padding:12px 10px!important;border:0!important;border-radius:999px!important;font-size:21px!important;font-weight:900!important;color:#e7effb!important;background:transparent!important;box-shadow:none!important}
.pb .pb-seg button.on{color:#fff!important;background:linear-gradient(100deg,#ff7a18,#ff6508)!important;box-shadow:0 4px 12px rgba(255,105,15,.24)!important}
.pb-weeks{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.pb .pb-weeks button{width:auto;min-height:38px;padding:8px 14px!important;border:1px solid rgba(255,255,255,.18)!important;border-radius:999px!important;font-size:13px!important;font-weight:800!important;color:#eaf4ff!important;background:rgba(255,255,255,.12)!important;box-shadow:none!important}
.pb .pb-weeks button.on{color:#12365d!important;background:#fde68a!important}
@media(max-width:520px){.pb{padding:22px 22px 20px;border-radius:27px}.pb-row{grid-template-columns:72px minmax(0,1fr) 72px;gap:12px}.pb .pb-row>.pb-nav{width:72px!important;height:80px!important;font-size:38px!important}.pb-month{height:80px;gap:7px!important;padding:6px 8px!important}.pb-calendar{font-size:27px}.pb-current{font-size:clamp(16px,4.3vw,22px)}.pb-seg{margin-top:18px;padding:6px}.pb .pb-seg button{min-height:70px;font-size:20px!important}}
@media(max-width:380px){.pb{padding:17px 14px}.pb-row{grid-template-columns:58px minmax(0,1fr) 58px;gap:8px}.pb .pb-row>.pb-nav{width:58px!important;height:66px!important;font-size:34px!important}.pb-month{height:66px;gap:5px!important}.pb-calendar{font-size:23px}.pb-current{font-size:15px}.pb .pb-seg button{min-height:58px;font-size:17px!important}}
`;
