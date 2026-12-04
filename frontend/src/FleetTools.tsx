import { useEffect, useMemo, useState } from "react";
import { listPayments, listServices, listTyres, listInsurances, listChallenges } from "./api";
import { listIncome, type IncomeRow } from "./incomeApi";
import { addDays, shortDate, todayYMD, tsh } from "./format";
import type { InsuranceRecord, PaymentRecord, ServiceRecord, TyreRecord, Vehicle } from "./types";
import type { Challenge } from "./api";

type Tab = "notifications" | "calendar" | "receipts" | "search" | "health";
type EventRow = { id: string; date: string; title: string; detail: string; vehicle: string; kind: string; amount?: number };
type ReceiptRow = { id: string; date: string; vehicle: string; type: string; detail: string; amount: number; reference: string };

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: "notifications", label: "Arifa", icon: "🔔" },
  { key: "calendar", label: "Kalenda", icon: "📅" },
  { key: "receipts", label: "Risiti", icon: "🧾" },
  { key: "search", label: "Tafuta", icon: "🔎" },
  { key: "health", label: "Vehicle Health", icon: "🛠️" },
];
const addMonths = (date: string, months: number) => {
  const [y, m, d] = date.split("-").map(Number);
  const dt = new Date(y, m - 1 + months, d);
  if (dt.getDate() !== d) dt.setDate(0);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
};
const fmt = (d: string) => d ? shortDate(d) + " " + d.slice(0, 4) : "—";

export default function FleetTools({ vehicles, mode = "receipts" }: { vehicles: Vehicle[]; mode?: "service" | "receipts" }) {
  const [tab, setTab] = useState<Tab>(mode === "service" ? "calendar" : "receipts");
  const visibleTabs = mode === "service" ? TABS.filter(t => ["calendar", "search", "health"].includes(t.key)) : TABS.filter(t => t.key === "receipts");
  const [payments, setPayments] = useState<(PaymentRecord & { vehicleId: number })[]>([]);
  const [services, setServices] = useState<(ServiceRecord & { vehicleId: number })[]>([]);
  const [tyres, setTyres] = useState<(TyreRecord & { vehicleId: number })[]>([]);
  const [insurances, setInsurances] = useState<(InsuranceRecord & { vehicleId: number })[]>([]);
  const [income, setIncome] = useState<(IncomeRow & { vehicleId: number })[]>([]);
  const [challenges, setChallenges] = useState<Challenge[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [selectedDate, setSelectedDate] = useState(todayYMD().slice(0, 7));

  useEffect(() => {
    let live = true;
    setBusy(true); setError("");
    Promise.all(vehicles.map(async (v) => {
      const [p, s, t, i, r] = await Promise.all([
        listPayments(v.id), listServices(v.id), listTyres(v.id), listInsurances(v.id),
        listIncome(v.id),
      ]);
      return {
        payments: p.map(x => ({ ...x, vehicleId: v.id })),
        services: s.map(x => ({ ...x, vehicleId: v.id })),
        tyres: t.map(x => ({ ...x, vehicleId: v.id })),
        insurances: i.map(x => ({ ...x, vehicleId: v.id })),
        income: r.map(x => ({ ...x, vehicleId: v.id })),
      };
    })).then(async (parts) => {
      const ch = await listChallenges("ALL", "ALL");
      if (!live) return;
      setPayments(parts.flatMap(x => x.payments));
      setServices(parts.flatMap(x => x.services));
      setTyres(parts.flatMap(x => x.tyres));
      setInsurances(parts.flatMap(x => x.insurances));
      setIncome(parts.flatMap(x => x.income));
      setChallenges(ch);
    }).catch((e: Error) => { if (live) setError(e.message); })
      .finally(() => { if (live) setBusy(false); });
    return () => { live = false; };
  }, [vehicles]);

  const vehicleName = (id: number) => vehicles.find(v => v.id === id)?.name ?? "Gari";
  const events = useMemo<EventRow[]>(() => {
    const rows: EventRow[] = [];
    payments.forEach(p => {
      if (p.end_date && !p.is_paid) rows.push({
        id: `pay-${p.id}`, date: p.end_date, title: `${p.payment_type} – deadline`,
        detail: `Malipo ya serikali ambayo bado hayajalipwa · ${tsh(p.amount)}`,
        vehicle: vehicleName(p.vehicleId), kind: "deadline", amount: p.amount,
      });
    });
    insurances.forEach(i => {
      const expiry = addMonths(i.day, i.months || 12);
      rows.push({ id: `ins-${i.id}`, date: expiry, title: "Bima inaisha", detail: i.insurance_type || "Bima", vehicle: vehicleName(i.vehicleId), kind: "insurance" });
    });
    services.forEach(s => rows.push({
      id: `srv-${s.id}`, date: s.day, title: "Service iliyofanyika",
      detail: `${s.tool || "Service"} · ${tsh(s.total)}`, vehicle: vehicleName(s.vehicleId), kind: "service", amount: s.total,
    }));
    return rows.sort((a,b) => a.date.localeCompare(b.date));
  }, [payments, insurances, services, vehicles]);

  const notifications = useMemo(() => {
    const today = todayYMD();
    const limit = addDays(today, 30);
    const lowerLimit = addDays(today, -30);
    const rows: EventRow[] = events.filter(e => e.kind !== "service" && e.date >= lowerLimit && e.date <= limit)
      .map(e => ({ ...e, detail: e.date < today ? "IMEPITA · " + e.detail : e.date === today ? "LEO · " + e.detail : e.detail }));
    challenges.filter(c => c.status === "open").forEach(c => rows.push({
      id: `challenge-${c.id}`, date: c.created_at.slice(0,10), title: "Changamoto haijatatuliwa",
      detail: c.title, vehicle: c.vehicle_name, kind: "challenge",
    }));
    return rows.sort((a,b) => a.date.localeCompare(b.date));
  }, [events, challenges]);

  const receipts = useMemo<ReceiptRow[]>(() => [
    ...income.map(x => ({ id: `income-${x.id}`, date: x.day, vehicle: vehicleName(x.vehicleId), type: "Mapato", detail: x.note || (x.is_excess ? "Mapato ya ziada" : "Mapato ya kawaida"), amount: x.amount, reference: `INC-${x.id}` })),
    ...payments.map(x => ({ id: `payment-${x.id}`, date: x.day, vehicle: vehicleName(x.vehicleId), type: "Malipo", detail: x.payment_type + (x.note ? " · " + x.note : ""), amount: x.amount, reference: `PAY-${x.id}` })),
    ...services.map(x => ({ id: `service-${x.id}`, date: x.day, vehicle: vehicleName(x.vehicleId), type: "Service", detail: `${x.tool} × ${x.count}`, amount: x.total, reference: `SRV-${x.id}` })),
    ...tyres.map(x => ({ id: `tyre-${x.id}`, date: x.day, vehicle: vehicleName(x.vehicleId), type: "Tairi", detail: x.tyre_number || x.note || "Tairi", amount: x.amount, reference: `TYR-${x.id}` })),
    ...insurances.map(x => ({ id: `insurance-${x.id}`, date: x.day, vehicle: vehicleName(x.vehicleId), type: "Bima", detail: x.insurance_type || "Bima", amount: x.amount, reference: `INS-${x.id}` })),
  ].sort((a,b) => b.date.localeCompare(a.date)), [income, payments, services, tyres, insurances, vehicles]);

  const searchResults = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return [
      ...receipts.filter(r => [r.vehicle,r.type,r.detail,r.reference,r.date,String(r.amount)].join(" ").toLowerCase().includes(q))
        .map(r => ({ id:r.id, title:`${r.type} · ${r.vehicle}`, detail:`${fmt(r.date)} · ${r.detail} · ${tsh(r.amount)}`, date:r.date })),
      ...challenges.filter(c => [c.title,c.description,c.vehicle_name,c.status].join(" ").toLowerCase().includes(q))
        .map(c => ({ id:`c-${c.id}`, title:`Changamoto · ${c.vehicle_name}`, detail:c.title, date:c.created_at.slice(0,10) })),
    ].sort((a,b) => b.date.localeCompare(a.date)).slice(0,60);
  }, [query, receipts, challenges]);

  const monthEvents = events.filter(e => e.date.startsWith(selectedDate));
  const monthTitle = new Date(Number(selectedDate.slice(0,4)), Number(selectedDate.slice(5,7))-1, 1).toLocaleDateString("sw-TZ", { month:"long", year:"numeric" });
  const health = vehicles.map(v => {
    const ss = services.filter(x => x.vehicleId === v.id).sort((a,b) => b.day.localeCompare(a.day));
    const ts = tyres.filter(x => x.vehicleId === v.id).sort((a,b) => b.day.localeCompare(a.day));
    const ii = insurances.filter(x => x.vehicleId === v.id).map(x => ({ ...x, expiry:addMonths(x.day,x.months || 12) })).sort((a,b) => a.expiry.localeCompare(b.expiry));
    const serviceCost = ss.reduce((n,x) => n + x.total, 0);
    const tyreCost = ts.reduce((n,x) => n + x.amount, 0);
    const nextInsurance = ii.find(x => x.expiry >= todayYMD()) ?? ii[ii.length-1];
    return { vehicle:v, lastService:ss[0] ?? null, serviceCost, tyreCost, nextInsurance, serviceCount:ss.length };
  });

  function printReceipt(r: ReceiptRow) {
    const w = window.open("", "_blank", "width=520,height=720");
    if (!w) { setError("Ruhusu popup ili kufungua risiti."); return; }
    w.document.write(`<!doctype html><html><head><title>AdyBajaj muhtasari ${r.reference}</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font-family:Arial,sans-serif;padding:28px;color:#172033} .paper{max-width:420px;margin:auto;border:1px solid #ddd;border-radius:16px;padding:24px}h1{color:#0f766e;font-size:24px;margin:0}small{color:#64748b}.line{display:flex;justify-content:space-between;border-bottom:1px dashed #ddd;padding:12px 0}.total{font-size:22px;font-weight:bold;margin-top:18px;text-align:right}@media print{button{display:none}}</style></head><body><div class="paper"><h1>AdyBajaj</h1><small>MUHTASARI WA REKODI · ${r.type.toUpperCase()}</small><p><b>${r.reference}</b></p><div class="line"><span>Tarehe</span><b>${r.date}</b></div><div class="line"><span>Gari</span><b>${r.vehicle}</b></div><div class="line"><span>Maelezo</span><b>${r.detail}</b></div><div class="total">${tsh(r.amount)}</div><p style="text-align:center;color:#64748b;margin-top:24px">Muhtasari umetengenezwa na AdyBajaj</p><p style="font-size:11px;color:#b45309;text-align:center">Huu si risiti rasmi ya TRA wala uthibitisho wa malipo kutoka kwa taasisi husika.</p><button onclick="window.print()">Print / Save PDF</button></div></body></html>`);
    w.document.close();
    w.focus();
  }

  return <div className={"ft-page " + (mode === "service" ? "ft-embedded" : "")}>
    <style>{CSS}</style>
    {mode === "receipts" && <div className="ft-heading"><div><span className="ft-kicker">ADYBAJAJ WORKSPACE</span><h2>Digital Receipts</h2><p>Muhtasari wa miamala na rekodi za magari.</p></div><span className="ft-total">{vehicles.length} Magari</span></div>}
    <div className="ft-tabs">{visibleTabs.map(t => <button key={t.key} className={tab===t.key?"active":""} onClick={()=>setTab(t.key)}><span>{t.icon}</span>{t.label}{t.key==="notifications" && notifications.length>0 && <i>{notifications.length}</i>}</button>)}</div>
    {mode === "service" && <div className="ft-service-intro"><b>Service Workspace</b><span>Kalenda, deep search na afya ya magari yako sehemu moja.</span></div>}
    {busy && <div className="ft-state">Inakusanya taarifa za magari...</div>}
    {error && <div className="ft-error">{error}</div>}
    {!busy && <>
      {tab==="notifications" && <section className="ft-panel"><div className="ft-panel-title"><div><h3>Notification Center</h3><p>Matukio yanayohitaji uangalizi.</p></div><b>{notifications.length} Arifa</b></div>
        {notifications.length===0 ? <div className="ft-empty">Hakuna arifa mpya kwa sasa.</div> : notifications.map(n=><article className="ft-row" key={n.id}><span className={"ft-dot "+n.kind}></span><div className="ft-row-main"><b>{n.title}</b><p>{n.vehicle} · {n.detail}</p></div><time>{fmt(n.date)}</time></article>)}
      </section>}
      {tab==="calendar" && <section className="ft-panel"><div className="ft-panel-title"><div><h3>Business Calendar</h3><p>Deadlines, bima na historia ya service.</p></div></div><div className="ft-month"><button onClick={()=>setSelectedDate(m=>{const d=new Date(Number(m.slice(0,4)),Number(m.slice(5,7))-2,1);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}`;})}>‹</button><b>{monthTitle}</b><button onClick={()=>setSelectedDate(m=>{const d=new Date(Number(m.slice(0,4)),Number(m.slice(5,7)),1);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}`;})}>›</button></div>
        <div className="ft-calendar-list">{monthEvents.length===0?<div className="ft-empty">Hakuna matukio katika mwezi huu.</div>:monthEvents.map(e=><article className="ft-row" key={e.id}><span className={"ft-date "+e.kind}>{e.date.slice(8,10)}</span><div className="ft-row-main"><b>{e.title}</b><p>{e.vehicle} · {e.detail}</p></div><time>{fmt(e.date)}</time></article>)}</div>
      </section>}
      {tab==="receipts" && <section className="ft-panel"><div className="ft-panel-title"><div><h3>Digital Receipts</h3><p>Chagua rekodi ili kutengeneza muhtasari wa kuchapisha au kuhifadhi PDF.</p></div><b>{receipts.length} Rekodi</b></div>
        {receipts.length===0?<div className="ft-empty">Hakuna rekodi za risiti.</div>:<div className="ft-table-wrap"><table className="ft-table"><thead><tr><th>Tarehe</th><th>Gari / Aina</th><th>Kiasi</th><th></th></tr></thead><tbody>{receipts.slice(0,100).map(r=><tr key={r.id}><td>{fmt(r.date)}</td><td><b>{r.vehicle}</b><small>{r.type} · {r.reference}</small></td><td>{tsh(r.amount)}</td><td><button className="ft-action" onClick={()=>{printReceipt(r);}}>Risiti</button></td></tr>)}</tbody></table></div>}
      </section>}
      {tab==="search" && <section className="ft-panel"><div className="ft-panel-title"><div><h3>Advanced Search</h3><p>Tafuta kwenye rekodi za magari na changamoto.</p></div></div><input className="ft-search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Andika jina la gari, tarehe, aina, kiasi au namba ya risiti..." />{query.trim() && <p className="ft-muted">{searchResults.length} matokeo (kiwango cha juu 60)</p>}
        {query.trim() && searchResults.map(r=><article className="ft-row" key={r.id}><span className="ft-dot search"></span><div className="ft-row-main"><b>{r.title}</b><p>{r.detail}</p></div><time>{fmt(r.date)}</time></article>)}
      </section>}
      {tab==="health" && <section className="ft-panel"><div className="ft-panel-title"><div><h3>Vehicle Health</h3><p>Muhtasari wa service, matairi na bima kwa kila gari.</p></div></div>
        {health.map(h=><article className="ft-health" key={h.vehicle.id}><div className="ft-health-head"><b>🚗 {h.vehicle.name}</b><span>{h.serviceCount} Service</span></div><div className="ft-health-grid"><div><small>Service ya mwisho</small><b>{h.lastService?fmt(h.lastService.day):"Hakuna rekodi"}</b></div><div><small>Gharama za service</small><b>{tsh(h.serviceCost)}</b></div><div><small>Gharama za matairi</small><b>{tsh(h.tyreCost)}</b></div><div><small>Bima inaisha</small><b>{h.nextInsurance?fmt(h.nextInsurance.expiry):"Haijaingizwa"}</b></div></div><p className="ft-muted">Taarifa hizi ni historia ya rekodi zilizohifadhiwa. Makadirio ya service ijayo yatahitaji mileage au service interval.</p></article>)}
      </section>}
    </>}
  </div>;
}

const CSS = `
.ft-page{color:var(--ink-1,#172033)}.ft-embedded{margin-top:18px}.ft-service-intro{display:flex;flex-direction:column;gap:3px;margin:4px 2px 10px}.ft-service-intro b{font-size:15px}.ft-service-intro span{font-size:11px;color:var(--ink-3,#64748b)}.ft-embedded{margin-top:18px}.ft-service-intro{display:flex;flex-direction:column;gap:3px;margin:4px 2px 10px}.ft-service-intro b{font-size:15px}.ft-service-intro span{font-size:11px;color:var(--ink-3,#64748b)}.ft-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:18px;border-radius:22px;background:linear-gradient(135deg,#0f766e,#164e63);color:white;margin-bottom:14px}.ft-heading h2{margin:3px 0;font-size:23px;color:white}.ft-heading p{margin:0;color:#d1fae5;font-size:13px}.ft-kicker{font-size:10px;letter-spacing:1.5px;font-weight:800;color:#a7f3d0}.ft-total{white-space:nowrap;background:#ffffff20;padding:8px 12px;border-radius:99px;font-size:12px;font-weight:800}.ft-tabs{display:flex;gap:7px;overflow-x:auto;padding:3px 1px 12px}.ft-tabs button{flex:none;border:1px solid var(--line,#e2e8f0);background:var(--surface,#fff);color:var(--ink-2,#334155);border-radius:13px;padding:10px 12px;font:inherit;font-size:12px;font-weight:750;display:flex;align-items:center;gap:6px}.ft-tabs button.active{background:#0f766e;color:white;border-color:#0f766e}.ft-tabs i{font-style:normal;background:#ef4444;color:white;border-radius:99px;padding:1px 6px;font-size:10px}.ft-panel{background:var(--surface,#fff);border:1px solid var(--line,#e2e8f0);border-radius:20px;padding:16px;box-shadow:var(--sh-sm,0 2px 8px #0001)}.ft-panel-title{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}.ft-panel-title h3{margin:0;font-size:17px}.ft-panel-title p{margin:3px 0 0;color:var(--ink-3,#64748b);font-size:12px}.ft-panel-title>b{font-size:12px;color:#0f766e;white-space:nowrap}.ft-row{display:flex;align-items:center;gap:11px;padding:12px 0;border-top:1px solid var(--line-soft,#f1f5f9)}.ft-row-main{flex:1;min-width:0}.ft-row-main>b{font-size:13px}.ft-row-main p{margin:3px 0 0;color:var(--ink-3,#64748b);font-size:12px;overflow-wrap:anywhere}.ft-row time{font-size:11px;color:var(--ink-3,#64748b);white-space:nowrap}.ft-dot{width:10px;height:10px;border-radius:50%;background:#0f766e;flex:none}.ft-dot.deadline{background:#ef4444}.ft-dot.insurance{background:#f59e0b}.ft-dot.challenge{background:#8b5cf6}.ft-dot.search{background:#0ea5e9}.ft-date{width:38px;height:38px;display:grid;place-items:center;border-radius:12px;background:#e0f2fe;color:#075985;font-weight:800;flex:none}.ft-date.deadline{background:#fee2e2;color:#b91c1c}.ft-date.insurance{background:#fef3c7;color:#92400e}.ft-month{display:flex;align-items:center;justify-content:space-between;margin:12px 0 8px;padding:8px;background:var(--surface-2,#f8fafc);border-radius:12px}.ft-month button{border:0;border-radius:9px;padding:7px 14px;background:var(--surface,#fff);font-size:20px;color:var(--ink-1)}.ft-month b{text-transform:capitalize}.ft-empty,.ft-state{padding:24px 10px;text-align:center;color:var(--ink-3,#64748b);font-size:13px}.ft-error{padding:12px;margin:10px 0;background:#fee2e2;color:#991b1b;border-radius:12px;font-size:13px}.ft-table-wrap{overflow:auto}.ft-table{width:100%;border-collapse:collapse;font-size:12px}.ft-table th,.ft-table td{text-align:left;padding:11px 8px;border-bottom:1px solid var(--line-soft,#f1f5f9);white-space:nowrap}.ft-table th{color:var(--ink-3,#64748b);font-size:10px;text-transform:uppercase}.ft-table td small{display:block;color:var(--ink-3,#64748b);margin-top:3px}.ft-action{border:0;border-radius:9px;background:#ccfbf1;color:#115e59;padding:7px 10px;font-weight:800}.ft-search{width:100%;padding:13px;border:1px solid var(--line,#e2e8f0);border-radius:13px;font:inherit;font-size:13px;background:var(--surface,#fff);color:var(--ink-1)}.ft-muted{font-size:11px;color:var(--ink-3,#64748b);margin:9px 0}.ft-health{padding:14px 0;border-top:1px solid var(--line-soft,#f1f5f9)}.ft-health-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}.ft-health-head span{font-size:11px;background:#ccfbf1;color:#115e59;border-radius:99px;padding:5px 9px}.ft-health-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.ft-health-grid>div{background:var(--surface-2,#f8fafc);border-radius:12px;padding:10px;min-width:0}.ft-health-grid small{display:block;font-size:10px;color:var(--ink-3,#64748b);margin-bottom:4px}.ft-health-grid b{font-size:12px;overflow-wrap:anywhere}.ft-health .ft-muted{margin-bottom:0}@media(max-width:520px){.ft-heading{padding:14px}.ft-heading h2{font-size:20px}.ft-total{font-size:10px}.ft-panel{padding:12px}.ft-row{gap:8px}.ft-row time{font-size:10px}.ft-health-grid{gap:7px}}`;
