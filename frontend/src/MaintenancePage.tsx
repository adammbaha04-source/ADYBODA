import { useCallback, useEffect, useMemo, useState } from "react";
import {
  cancelMaintenance, completeMaintenance, createMaintenance, listMaintenance,
  startMaintenance, updateMaintenance, type MaintenanceSchedule,
} from "./api";
import type { Vehicle } from "./types";
import "./maintenance.css";

const CATEGORIES = [
  ["engine", "Engine maintenance"], ["oil", "Engine oil change"], ["brakes", "Brake system"],
  ["tyres", "Tyres and wheels"], ["electrical", "Electrical system"], ["suspension", "Suspension"],
  ["transmission", "Clutch and transmission"], ["inspection", "General inspection"], ["other", "Other repairs"],
];
const money = (n: number) => "TSh " + new Intl.NumberFormat("en-TZ").format(n || 0);
const ymd = (d: Date) => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
const parse = (s: string) => { const [y,m,d] = s.split("-").map(Number); return new Date(y,m-1,d); };
const pretty = (s: string) => parse(s).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"});
const today = () => ymd(new Date());
const blankForm = (date: string, vehicle: number) => ({
  vehicle, title:"", category:"oil", scheduled_date:date, repeat_type:"none" as MaintenanceSchedule["repeat_type"],
  repeat_interval:1, estimated_cost:0, mechanic:"", notes:"",
});
type FormData = ReturnType<typeof blankForm>;

export default function MaintenancePage({ vehicles, canManage = true }: { vehicles: Vehicle[]; canManage?: boolean }) {
  const [items,setItems] = useState<MaintenanceSchedule[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [month,setMonth] = useState(() => { const d=new Date(); return new Date(d.getFullYear(),d.getMonth(),1); });
  const [selected,setSelected] = useState(today());
  const [form,setForm] = useState<FormData|null>(null);
  const [editing,setEditing] = useState<number|null>(null);
  const [detail,setDetail] = useState<MaintenanceSchedule|null>(null);
  const [completeCost,setCompleteCost] = useState("");
  const [createServiceRecord,setCreateServiceRecord] = useState(false);
  const [saving,setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setItems(await listMaintenance()); setError(""); }
    catch(e) { setError((e as Error).message); }
    finally { setLoading(false); }
  },[]);
  useEffect(()=>{ void load(); },[load]);

  const monthKey = `${month.getFullYear()}-${String(month.getMonth()+1).padStart(2,"0")}`;
  const days = useMemo(() => {
    const first=new Date(month.getFullYear(),month.getMonth(),1);
    const offset=(first.getDay()+6)%7;
    const start=new Date(first); start.setDate(first.getDate()-offset);
    return Array.from({length:42},(_,i)=>{const d=new Date(start);d.setDate(start.getDate()+i);return d;});
  },[month]);
  const active = items.filter(x=>x.status!=="cancelled");
  const overdue = active.filter(x=>x.status!=="completed" && x.scheduled_date<today());
  const dueSoon = active.filter(x=>x.status!=="completed" && x.scheduled_date>=today() && x.scheduled_date<=ymd(new Date(Date.now()+7*86400000)));
  const scheduled = active.filter(x=>x.status==="scheduled");
  const inProgress = active.filter(x=>x.status==="in_progress");
  const selectedItems = active.filter(x=>x.scheduled_date===selected).sort((a,b)=>a.scheduled_date.localeCompare(b.scheduled_date));
  const upcoming = active.filter(x=>x.status!=="completed" && x.scheduled_date>=today()).sort((a,b)=>a.scheduled_date.localeCompare(b.scheduled_date)).slice(0,6);

  function openNew(date=selected) {
    setEditing(null);
    setForm(blankForm(date,vehicles[0]?.id||0));
  }
  function openEdit(item: MaintenanceSchedule) {
    setDetail(null); setEditing(item.id);
    setForm({vehicle:item.vehicle,title:item.title,category:item.category,scheduled_date:item.scheduled_date,
      repeat_type:item.repeat_type,repeat_interval:item.repeat_interval,estimated_cost:item.estimated_cost,
      mechanic:item.mechanic,notes:item.notes});
  }
  async function save() {
    if(!form || !form.vehicle || !form.title.trim() || !form.scheduled_date) return;
    setSaving(true);
    try {
      if(editing) await updateMaintenance(editing,form);
      else await createMaintenance(form);
      setForm(null); setEditing(null); await load();
    } catch(e) { setError((e as Error).message); }
    finally { setSaving(false); }
  }
  async function run(action: "start"|"cancel"|"complete", item: MaintenanceSchedule) {
    try {
      if(action==="start") await startMaintenance(item.id);
      if(action==="cancel") { if(!window.confirm("Cancel this maintenance schedule?")) return; await cancelMaintenance(item.id); }
      if(action==="complete") {
        const amount=Number(completeCost);
        if(!Number.isFinite(amount)||amount<0) {setError("Enter a valid actual cost.");return;}
        await completeMaintenance(item.id,amount,today(),createServiceRecord);
      }
      setDetail(null); setCompleteCost(""); setCreateServiceRecord(false); await load();
    } catch(e) { setError((e as Error).message); }
  }
  const statusLabel: Record<string,string> = {scheduled:"Scheduled",in_progress:"In progress",completed:"Completed",cancelled:"Cancelled"};
  const statusFor = (x:MaintenanceSchedule) => x.status==="scheduled" && x.scheduled_date<today() ? "overdue" : x.status;
  const statusText = (x:MaintenanceSchedule) => statusFor(x)==="overdue"?"Overdue":statusLabel[x.status]||x.status;

  return <main className="mc-page">
    <div className="mc-heading"><div><span className="mc-eyebrow">FLEET CARE</span><h1>Maintenance Calendar</h1><p>Plan, track and complete maintenance for your bajaj fleet.</p></div>
      {canManage && <button className="mc-primary" onClick={()=>openNew()}>＋ Schedule maintenance</button>}
    </div>
    <section className="mc-stats">
      <article className="mc-stat mc-red"><span>Overdue</span><strong>{overdue.length}</strong><small>Past due date</small></article>
      <article className="mc-stat mc-amber"><span>Due soon</span><strong>{dueSoon.length}</strong><small>Next 7 days</small></article>
      <article className="mc-stat mc-blue"><span>Scheduled</span><strong>{scheduled.length}</strong><small>Planned jobs</small></article>
      <article className="mc-stat mc-purple"><span>In progress</span><strong>{inProgress.length}</strong><small>Currently being repaired</small></article>
    </section>
    {error && <div className="mc-error" role="alert">{error}<button onClick={()=>setError("")}>×</button></div>}
    <div className="mc-layout">
      <section className="mc-calendar">
        <div className="mc-cal-head"><div><h2>{month.toLocaleDateString("en-US",{month:"long",year:"numeric"})}</h2><small>Monthly maintenance overview</small></div>
          <div className="mc-cal-nav"><button onClick={()=>setMonth(new Date(month.getFullYear(),month.getMonth()-1,1))} aria-label="Previous month">‹</button><button onClick={()=>{setMonth(new Date(new Date().getFullYear(),new Date().getMonth(),1));setSelected(today());}}>Today</button><button onClick={()=>setMonth(new Date(month.getFullYear(),month.getMonth()+1,1))} aria-label="Next month">›</button></div>
        </div>
        <div className="mc-weekdays">{["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(d=><span key={d}>{d}</span>)}</div>
        <div className="mc-grid">{days.map((d,i)=>{const key=ymd(d),events=active.filter(x=>x.scheduled_date===key);return <button key={key} className={"mc-day"+(d.getMonth()!==month.getMonth()?" mc-muted":"")+(key===selected?" mc-selected":"")+(key===today()?" mc-today":"")} onClick={()=>setSelected(key)}><span>{d.getDate()}</span>{events.slice(0,2).map(e=><i key={e.id} className={"mc-dot "+statusFor(e)} title={e.title}>{e.title}</i>)}{events.length>2&&<small>+{events.length-2} more</small>}</button>;})}</div>
        <div className="mc-legend"><span><i className="scheduled"/>Scheduled</span><span><i className="overdue"/>Overdue</span><span><i className="in_progress"/>In progress</span><span><i className="completed"/>Completed</span></div>
      </section>
      <aside className="mc-agenda">
        <div className="mc-agenda-head"><div><h2>Selected day</h2><small>{pretty(selected)}</small></div>{canManage&&<button onClick={()=>openNew(selected)}>＋ Add</button>}</div>
        {selectedItems.length===0?<div className="mc-empty"><span>🗓️</span><b>No maintenance planned</b><small>Choose another date or schedule a task.</small></div>:selectedItems.map(x=><button key={x.id} className="mc-agenda-item" onClick={()=>setDetail(x)}><i className={statusFor(x)}/><span><b>{x.title}</b><small>{x.vehicle_name} · {pretty(x.scheduled_date)}</small></span><em>{statusText(x)}</em></button>)}
      </aside>
    </div>
    <section className="mc-upcoming"><div className="mc-section-title"><div><h2>Upcoming maintenance</h2><p>Next scheduled work across your fleet</p></div><span>{upcoming.length} items</span></div>
      {upcoming.length===0?<p className="mc-empty-inline">No upcoming maintenance. Your fleet is clear for now.</p>:upcoming.map(x=><button className="mc-upcoming-row" key={x.id} onClick={()=>setDetail(x)}><span className="mc-datebox"><b>{parse(x.scheduled_date).getDate()}</b><small>{parse(x.scheduled_date).toLocaleDateString("en-US",{month:"short"})}</small></span><span className="mc-upcoming-main"><b>{x.title}</b><small>{x.vehicle_name} · {CATEGORIES.find(c=>c[0]===x.category)?.[1]||"Maintenance"}</small></span><span className={"mc-status "+statusFor(x)}>{statusText(x)}</span><strong>{money(x.estimated_cost)}</strong></button>)}
    </section>
    {form&&<div className="mc-overlay" onClick={()=>setForm(null)}><section className="mc-modal" onClick={e=>e.stopPropagation()}><header><div><h2>{editing?"Edit maintenance":"Schedule maintenance"}</h2><p>Add a planned maintenance task.</p></div><button onClick={()=>setForm(null)}>×</button></header>
      <div className="mc-form-grid"><label>Bajaj / vehicle<select value={form.vehicle} onChange={e=>setForm({...form,vehicle:Number(e.target.value)})}>{vehicles.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
      <label>Maintenance category<select value={form.category} onChange={e=>setForm({...form,category:e.target.value})}>{CATEGORIES.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
      <label className="mc-full">Maintenance title<input value={form.title} onChange={e=>setForm({...form,title:e.target.value})} placeholder="e.g. Change engine oil"/></label>
      <label>Scheduled date<input type="date" value={form.scheduled_date} onChange={e=>setForm({...form,scheduled_date:e.target.value})}/></label>
      <label>Estimated cost (TSh)<input type="number" min="0" value={form.estimated_cost} onChange={e=>setForm({...form,estimated_cost:Number(e.target.value)})}/></label>
      <label>Repeat schedule<select value={form.repeat_type} onChange={e=>setForm({...form,repeat_type:e.target.value as FormData["repeat_type"]})}><option value="none">One time</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="custom">Custom interval</option></select></label>
      {form.repeat_type==="custom"&&<label>Repeat every (weeks)<input type="number" min="1" value={form.repeat_interval} onChange={e=>setForm({...form,repeat_interval:Math.max(1,Number(e.target.value))})}/></label>}
      <label>Mechanic / garage<input value={form.mechanic} onChange={e=>setForm({...form,mechanic:e.target.value})} placeholder="Garage or mechanic"/></label>
      <label className="mc-full">Notes<textarea rows={3} value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="Additional instructions"/></label></div>
      <footer><button className="mc-secondary" onClick={()=>setForm(null)}>Cancel</button><button className="mc-primary" disabled={saving} onClick={()=>void save()}>{saving?"Saving…":editing?"Save changes":"Save schedule"}</button></footer>
    </section></div>}
    {detail&&<div className="mc-overlay" onClick={()=>setDetail(null)}><section className="mc-modal" onClick={e=>e.stopPropagation()}><header><div><span className={"mc-status "+statusFor(detail)}>{statusText(detail)}</span><h2>{detail.title}</h2><p>{detail.vehicle_name} · {pretty(detail.scheduled_date)}</p></div><button onClick={()=>setDetail(null)}>×</button></header>
      <div className="mc-detail-grid"><div><small>Category</small><b>{CATEGORIES.find(c=>c[0]===detail.category)?.[1]||detail.category}</b></div><div><small>Estimated cost</small><b>{money(detail.estimated_cost)}</b></div><div><small>Mechanic / garage</small><b>{detail.mechanic||"Not assigned"}</b></div><div><small>Repeat</small><b>{detail.repeat_type==="none"?"One time":detail.repeat_type}</b></div>{detail.actual_cost!==null&&<div><small>Actual cost</small><b>{money(detail.actual_cost)}</b></div>}{detail.notes&&<div className="mc-full"><small>Notes</small><b>{detail.notes}</b></div>}</div>
      {canManage&&detail.status!=="completed"&&detail.status!=="cancelled"&&<div className="mc-complete-box"><label>Actual amount paid (TSh)<input type="number" min="0" value={completeCost} onChange={e=>setCompleteCost(e.target.value)} placeholder="Enter after work is finished"/></label><label className="mc-record-toggle"><input type="checkbox" checked={createServiceRecord} onChange={e=>setCreateServiceRecord(e.target.checked)}/> Also add this completed work to Service Records and business expenses</label></div>}
      <footer>{canManage&&<><button className="mc-secondary" onClick={()=>openEdit(detail)}>Edit</button>{detail.status==="scheduled"&&<button className="mc-secondary" onClick={()=>void run("start",detail)}>Start work</button>}{detail.status!=="completed"&&detail.status!=="cancelled"&&<button className="mc-secondary" onClick={()=>void run("cancel",detail)}>Cancel</button>}{detail.status!=="completed"&&detail.status!=="cancelled"&&<button className="mc-primary" onClick={()=>void run("complete",detail)}>Mark completed</button>}</>}</footer>
    </section></div>}
    {loading&&<div className="mc-loading">Loading maintenance records…</div>}
  </main>;
}
