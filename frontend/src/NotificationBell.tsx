import { useEffect, useMemo, useState } from "react";
import { listPayments, listInsurances, listChallenges, listMaintenance } from "./api";
import { addDays, shortDate, todayYMD, tsh } from "./format";
import type { PaymentRecord, InsuranceRecord, Vehicle } from "./types";
import type { Challenge, MaintenanceSchedule } from "./api";

type AlertRow = { id:string; date:string; title:string; detail:string; vehicle:string; kind:string };
const addMonths = (date:string, months:number) => {
  const [y,m,d] = date.split("-").map(Number);
  const dt = new Date(y, m - 1 + months, d);
  if (dt.getDate() !== d) dt.setDate(0);
  return `${dt.getFullYear()}-${String(dt.getMonth()+1).padStart(2,"0")}-${String(dt.getDate()).padStart(2,"0")}`;
};
const fmt = (date:string) => date ? shortDate(date) + " " + date.slice(0,4) : "—";
const READ_ALERTS_KEY = "adybajaj_read_alerts_v1";
function getReadAlertIds(): string[] {
  try {
    const value = localStorage.getItem(READ_ALERTS_KEY);
    const parsed = value ? JSON.parse(value) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === "string") : [];
  } catch { return []; }
}

export default function NotificationBell({ vehicles }: { vehicles: Vehicle[] }) {
  const [open,setOpen] = useState(false);
  const [payments,setPayments] = useState<(PaymentRecord & {vehicleId:number; vehicleName:string})[]>([]);
  const [insurances,setInsurances] = useState<(InsuranceRecord & {vehicleId:number; vehicleName:string})[]>([]);
  const [challenges,setChallenges] = useState<Challenge[]>([]);
  const [maintenance,setMaintenance] = useState<MaintenanceSchedule[]>([]);
  const [loaded,setLoaded] = useState(false);
  const [error,setError] = useState("");
  const [readAlertIds,setReadAlertIds] = useState<string[]>(getReadAlertIds);

  useEffect(() => {
    let live = true;
    setLoaded(false);
    Promise.all(vehicles.map(async v => {
      const [p,i] = await Promise.all([listPayments(v.id),listInsurances(v.id)]);
      return { payments:p.map(x=>({...x,vehicleId:v.id,vehicleName:v.name})), insurances:i.map(x=>({...x,vehicleId:v.id,vehicleName:v.name})) };
    })).then(async data => {
      const [c,m] = await Promise.all([listChallenges("ALL","ALL"),listMaintenance()]);
      if (!live) return;
      setPayments(data.flatMap(x=>x.payments));
      setInsurances(data.flatMap(x=>x.insurances));
      setChallenges(c);
      setMaintenance(m);
      setError("");
    }).catch((e:Error)=>{if(live)setError(e.message);})
      .finally(()=>{if(live)setLoaded(true);});
    return ()=>{live=false;};
  },[vehicles]);

  const alerts = useMemo<AlertRow[]>(()=>{
    const today=todayYMD(), lower=addDays(today,-30), upper=addDays(today,30);
    const rows:AlertRow[]=[];
    payments.forEach(p=>{
      if(p.end_date && !p.is_paid && p.end_date>=lower && p.end_date<=upper)
        rows.push({id:`pay-${p.id}`,date:p.end_date,title:"Deadline ya malipo",detail:`${p.payment_type} · ${tsh(p.amount)} bado haijalipwa`,vehicle:vehicles.find(v=>v.id===p.vehicleId)?.name||"Gari",kind:"deadline"});
    });
    insurances.forEach(i=>{
      const expiry=addMonths(i.day,i.months||12);
      if(expiry>=lower && expiry<=upper)
        rows.push({id:`ins-${i.id}`,date:expiry,title:"Bima inaisha",detail:i.insurance_type||"Bima",vehicle:vehicles.find(v=>v.id===i.vehicleId)?.name||"Gari",kind:"insurance"});
    });
    challenges.filter(c=>c.status==="open").forEach(c=>rows.push({id:`challenge-${c.id}`,date:c.created_at.slice(0,10),title:"Changamoto haijatatuliwa",detail:c.title,vehicle:c.vehicle_name,kind:"challenge"}));
    maintenance.filter(m=>["scheduled","in_progress"].includes(m.status) && m.scheduled_date<=upper).forEach(m=>rows.push({id:`maint-${m.id}`,date:m.scheduled_date,title:m.scheduled_date<today?"Maintenance imechelewa":"Maintenance inakaribia",detail:m.title,vehicle:m.vehicle_name,kind:m.scheduled_date<today?"maintenance-overdue":"maintenance"}));
    return rows.sort((a,b)=>a.date.localeCompare(b.date));
  },[payments,insurances,challenges,maintenance,vehicles]);

  const unreadCount = alerts.reduce((count, alert) => count + (readAlertIds.includes(alert.id) ? 0 : 1), 0);

  // Opening the notification panel marks the alerts currently displayed as read.
  // IDs are stored locally so the red badge stays cleared after refresh/re-login;
  // genuinely new alerts receive new IDs and will show the badge again.
  useEffect(() => {
    if (!open || !loaded || alerts.length === 0) return;
    setReadAlertIds((current) => {
      const next = Array.from(new Set([...current, ...alerts.map((alert) => alert.id)]));
      try { localStorage.setItem(READ_ALERTS_KEY, JSON.stringify(next)); } catch { /* storage may be unavailable */ }
      return next;
    });
  }, [open, loaded, alerts]);

  return <div className="ab-notify">
    <button type="button" className="ab-bell" aria-label="Arifa" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>
      <svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg>
      {unreadCount>0 && <span className="ab-bell-count">{unreadCount>99?"99+":unreadCount}</span>}
    </button>
    {open && <>
      <button className="ab-notify-dismiss" aria-label="Funga arifa" onClick={()=>setOpen(false)} />
      <section className="ab-notify-panel">
        <div className="ab-notify-head"><div><b>Arifa</b><small>Matukio yanayohitaji uangalizi</small></div><span>{unreadCount} mpya</span></div>
        {!loaded ? <p className="ab-notify-empty">Inapakia arifa...</p> : error ? <p className="ab-notify-empty">{error}</p> : alerts.length===0 ? <p className="ab-notify-empty">Hakuna arifa mpya kwa sasa.</p> : <div className="ab-notify-list">{alerts.map(a=><article className="ab-notify-row" key={a.id}><i className={a.kind}/><div><b>{a.title}</b><p>{a.vehicle} · {a.detail}</p></div><time>{fmt(a.date)}</time></article>)}</div>}
      </section>
    </>}
  </div>;
}
