import { useEffect, useMemo, useState } from "react";
import { listPayments, listInsurances, listChallenges, listMaintenanceNotifications, markMaintenanceNotificationRead, getPushConfig, savePushSubscription, type MaintenanceNotification } from "./api";
import { addDays, shortDate, todayYMD, tsh } from "./format";
import type { PaymentRecord, InsuranceRecord, Vehicle } from "./types";
import type { Challenge } from "./api";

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

export default function NotificationBell({ vehicles, onOpenMaintenance }: { vehicles: Vehicle[]; onOpenMaintenance: () => void }) {
  const [open,setOpen] = useState(false);
  const [payments,setPayments] = useState<(PaymentRecord & {vehicleId:number; vehicleName:string})[]>([]);
  const [insurances,setInsurances] = useState<(InsuranceRecord & {vehicleId:number; vehicleName:string})[]>([]);
  const [challenges,setChallenges] = useState<Challenge[]>([]);
  const [serverMaintenance,setServerMaintenance] = useState<MaintenanceNotification[]>([]);
  const [pushPublicKey,setPushPublicKey] = useState("");
  const [pushState,setPushState] = useState<"idle"|"working"|"enabled">("idle");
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
      const [c,reminders] = await Promise.all([listChallenges("ALL","ALL"),listMaintenanceNotifications()]);
      if (!live) return;
      setPayments(data.flatMap(x=>x.payments));
      setInsurances(data.flatMap(x=>x.insurances));
      setChallenges(c);
      setServerMaintenance(reminders);
      setError("");
    }).catch((e:Error)=>{if(live)setError(e.message);})
      .finally(()=>{if(live)setLoaded(true);});
    return ()=>{live=false;};
  },[vehicles]);

  useEffect(() => {
    let live = true;
    getPushConfig().then(config => { if (live && config.enabled) setPushPublicKey(config.public_key); }).catch(() => {});
    const refresh = () => listMaintenanceNotifications().then(setServerMaintenance).catch(() => {});
    const timer = window.setInterval(refresh, 60000);
    if ("serviceWorker" in navigator && "Notification" in window && Notification.permission === "granted" && "PushManager" in window) {
      // A browser subscription may already exist even when it was never saved
      // to this user's backend account. Re-sync it before showing "enabled".
      navigator.serviceWorker.ready
        .then(reg => reg.pushManager.getSubscription())
        .then(async sub => {
          if (!live || !sub) return;
          await savePushSubscription(sub);
          if (live) setPushState("enabled");
        })
        .catch((e: Error) => {
          if (!live) return;
          setPushState("idle");
          setError(e.message || "Imeshindikana kusawazisha arifa za simu.");
        });
    }
    return () => { live = false; window.clearInterval(timer); };
  }, []);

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
    return rows.sort((a,b)=>a.date.localeCompare(b.date));
  },[payments,insurances,challenges,vehicles]);

  const allAlerts = useMemo<AlertRow[]>(() => [
    ...alerts,
    ...serverMaintenance.map(n => ({ id: `server-maint-${n.id}`, date: n.scheduled_date, title: n.title, detail: n.body, vehicle: n.vehicle_name, kind: n.kind, serverId: n.id })),
  ].sort((a,b)=>a.date.localeCompare(b.date)), [alerts, serverMaintenance]);

  const unreadCount = alerts.reduce((count, alert) => count + (readAlertIds.includes(alert.id) ? 0 : 1), 0) + serverMaintenance.filter(n => !n.read_at).length;

  // Opening the notification panel marks the alerts currently displayed as read.
  // IDs are stored locally so the red badge stays cleared after refresh/re-login;
  // genuinely new alerts receive new IDs and will show the badge again.
  useEffect(() => {
    if (!open || !loaded) return;
    setReadAlertIds((current) => {
      const next = Array.from(new Set([...current, ...alerts.map((alert) => alert.id)]));
      try { localStorage.setItem(READ_ALERTS_KEY, JSON.stringify(next)); } catch { /* storage may be unavailable */ }
      return next;
    });
    serverMaintenance.filter(n => !n.read_at).forEach(n => { markMaintenanceNotificationRead(n.id).catch(() => {}); });
    setServerMaintenance(current => current.map(n => n.read_at ? n : ({ ...n, read_at: new Date().toISOString() })));
  }, [open, loaded, alerts]);

  async function enablePush() {
    if (!pushPublicKey || !("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return;
    setPushState("working");
    try {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") { setPushState("idle"); return; }
      const registration = await navigator.serviceWorker.ready;
      const padded = pushPublicKey.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - pushPublicKey.length % 4) % 4);
      const applicationServerKey = Uint8Array.from(atob(padded), c => c.charCodeAt(0));
      let subscription = await registration.pushManager.getSubscription();
      if (!subscription) subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey });
      await savePushSubscription(subscription);
      setPushState("enabled");
    } catch (e) { setPushState("idle"); setError((e as Error).message || "Imeshindikana kuwasha arifa za simu."); }
  }

  return <div className="ab-notify">
    <button type="button" className="ab-bell" aria-label="Arifa" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>
      <svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg>
      {unreadCount>0 && <span className="ab-bell-count">{unreadCount>99?"99+":unreadCount}</span>}
    </button>
    {open && <>
      <button className="ab-notify-dismiss" aria-label="Funga arifa" onClick={()=>setOpen(false)} />
      <section className="ab-notify-panel">
        <div className="ab-notify-head"><div><b>Arifa</b><small>Matukio yanayohitaji uangalizi</small></div><span>{unreadCount} mpya</span></div>
        {pushPublicKey && <button type="button" disabled={pushState!=="idle"} onClick={enablePush} style={{margin:"10px 12px",padding:"9px 12px",borderRadius:9,border:0,background:"#e6f5ef",color:"#087a53",fontWeight:700}}>{pushState==="enabled"?"✓ Arifa za simu zimewashwa":pushState==="working"?"Inawezesha...":"Washa arifa kwenye simu"}</button>}
        {!loaded ? <p className="ab-notify-empty">Inapakia arifa...</p> : error ? <p className="ab-notify-empty">{error}</p> : allAlerts.length===0 ? <p className="ab-notify-empty">Hakuna arifa mpya kwa sasa.</p> : <div className="ab-notify-list">{allAlerts.map(a=><article className={"ab-notify-row"+(a.id.startsWith("server-maint-")?" ab-notify-maintenance":"")} key={a.id} onClick={a.id.startsWith("server-maint-")?()=>{setOpen(false);onOpenMaintenance();}:undefined} role={a.id.startsWith("server-maint-")?"button":undefined} tabIndex={a.id.startsWith("server-maint-")?0:undefined}><i className={a.kind}/><div><b>{a.title}</b><p>{a.vehicle} · {a.detail}</p></div><time>{fmt(a.date)}</time></article>)}</div>}
      </section>
    </>}
  </div>;
}
