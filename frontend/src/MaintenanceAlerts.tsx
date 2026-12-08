import { useEffect, useState } from "react";
import { listMaintenance, type MaintenanceSchedule } from "./api";

const ymd=(d:Date)=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
export default function MaintenanceAlerts({onOpen}:{onOpen:()=>void}) {
  const [rows,setRows]=useState<MaintenanceSchedule[]>([]);
  useEffect(()=>{let live=true;listMaintenance().then(x=>{if(live)setRows(x)}).catch(()=>{});return()=>{live=false}},[]);
  const today=ymd(new Date()), limit=ymd(new Date(Date.now()+7*86400000));
  const overdue=rows.filter(x=>["scheduled","in_progress"].includes(x.status)&&x.scheduled_date<today);
  const soon=rows.filter(x=>["scheduled","in_progress"].includes(x.status)&&x.scheduled_date>=today&&x.scheduled_date<=limit);
  if(!overdue.length&&!soon.length)return null;
  return <section className="mc-dashboard-alerts" aria-label="Maintenance reminders">
    {overdue.length>0&&<button className="mc-dashboard-alert mc-dashboard-overdue" onClick={onOpen}><span>⚠</span><b>{overdue.length} overdue maintenance {overdue.length===1?"task":"tasks"}</b><small>Needs attention</small><strong>View calendar →</strong></button>}
    {soon.length>0&&<button className="mc-dashboard-alert mc-dashboard-soon" onClick={onOpen}><span>◷</span><b>{soon.length} maintenance {soon.length===1?"task":"tasks"} due soon</b><small>Within the next 7 days</small><strong>View calendar →</strong></button>}
  </section>;
}