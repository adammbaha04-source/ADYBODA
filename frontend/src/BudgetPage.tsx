import { useEffect, useMemo, useState } from "react";
import {
  getBudgets, listExpenses, listInsurances, listPayments, listServices, listTyres,
  saveBudget, type BudgetPlan,
} from "./api";
import { tsh } from "./format";
import type { Vehicle } from "./types";

type Scope = "business" | "personal";
type BudgetCategory = { key: string; label: string; icon: string };
const CATEGORIES: Record<Scope, BudgetCategory[]> = {
  business: [
    { key: "service", label: "Service na vipuri", icon: "🔧" },
    { key: "tairi", label: "Matairi", icon: "🛞" },
    { key: "bima", label: "Bima", icon: "🛡️" },
    { key: "gov_tra", label: "TRA", icon: "🏛️" },
    { key: "gov_maegesho", label: "Maegesho", icon: "🅿️" },
    { key: "gov_wrong_parking", label: "Wrong Parking Fine", icon: "🚫" },
    { key: "gov_police", label: "Police Fine", icon: "👮" },
    { key: "deni", label: "Kulipa madeni", icon: "📑" },
    { key: "mengineyo", label: "Matumizi mengine", icon: "📦" },
  ],
  personal: [
    { key: "binafsi", label: "Matumizi binafsi", icon: "👤" },
    { key: "chakula", label: "Chakula", icon: "🍽️" },
    { key: "ofisi", label: "Ofisi", icon: "🏠" },
    { key: "mgonjwa", label: "Mgonjwa", icon: "🩺" },
    { key: "hospitali", label: "Hospitali", icon: "🏥" },
    { key: "michango", label: "Michango", icon: "🤝" },
    { key: "vocha", label: "Vocha", icon: "📱" },
    { key: "umeme", label: "Umeme", icon: "💡" },
    { key: "maji", label: "Maji", icon: "🚰" },
    { key: "mavazi", label: "Mavazi", icon: "👕" },
    { key: "makato", label: "Makato", icon: "💳" },
    { key: "mengineyo", label: "Mengineyo", icon: "🧾" },
  ],
};
const money = (value: number) => tsh(value);
const keyOf = (scope: Scope, category: string) => `${scope}:${category}`;

export default function BudgetPage({ month, vehicles }: { month: string; vehicles: Vehicle[] }) {
  const [scope, setScope] = useState<Scope>("business");
  const [plans, setPlans] = useState<BudgetPlan[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [actuals, setActuals] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState("");
  const [editingKey, setEditingKey] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      getBudgets(month),
      listExpenses(month),
      Promise.all(vehicles.map(async (vehicle) => {
        const [services, tyres, insurances, payments] = await Promise.all([
          listServices(vehicle.id), listTyres(vehicle.id), listInsurances(vehicle.id), listPayments(vehicle.id),
        ]);
        return { services, tyres, insurances, payments };
      })),
    ]).then(([budgetRows, personalRows, vehicleRows]) => {
      if (!active) return;
      setPlans(budgetRows);
      const nextDrafts: Record<string, string> = {};
      budgetRows.forEach((row) => { nextDrafts[keyOf(row.scope, row.category)] = String(row.amount); });
      setDrafts(nextDrafts);
      const nextActuals: Record<string, number> = {};
      const add = (key: string, amount: number) => { nextActuals[key] = (nextActuals[key] || 0) + amount; };
      personalRows.forEach((row) => {
        if (row.day.startsWith(month)) add(keyOf("personal", row.category), Number(row.amount) || 0);
      });
      vehicleRows.forEach((rows) => {
        rows.services.forEach((row) => { if (row.day.startsWith(month)) add(keyOf("business", "service"), row.total || row.count * row.unit_price); });
        rows.tyres.forEach((row) => { if (row.day.startsWith(month)) add(keyOf("business", "tairi"), row.amount); });
        rows.insurances.forEach((row) => { if (row.day.startsWith(month)) add(keyOf("business", "bima"), row.amount); });
        rows.payments.forEach((row) => {
          if (!row.day.startsWith(month)) return;
          const paymentCategory: Record<string, string> = { TRA: "gov_tra", maegesho: "gov_maegesho", wrong_parking: "gov_wrong_parking", police: "gov_police", debt_payment: "deni" };
          const category = paymentCategory[row.payment_type];
          if (category) add(keyOf("business", category), row.amount);
        });
      });
      setActuals(nextActuals);
    }).catch((e: Error) => { if (active) setError(e.message || "Imeshindikana kupakia bajeti."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [month, vehicles]);

  const rows = useMemo(() => CATEGORIES[scope].map((category) => {
    const key = keyOf(scope, category.key);
    const target = Number(drafts[key] ?? plans.find((p) => p.scope === scope && p.category === category.key)?.amount ?? 0) || 0;
    const actual = actuals[key] || 0;
    return { ...category, key, target, actual, remaining: target - actual, percent: target > 0 ? actual / target * 100 : 0 };
  }), [scope, drafts, plans, actuals]);
  const totalTarget = rows.reduce((sum, row) => sum + row.target, 0);
  const totalActual = rows.reduce((sum, row) => sum + row.actual, 0);
  const remaining = totalTarget - totalActual;

  async function save(row: typeof rows[number]) {
    const value = Number(drafts[row.key] ?? row.target);
    if (!Number.isSafeInteger(value) || value < 0) {
      setError("Weka kiasi sahihi cha bajeti kwa TSh.");
      return;
    }
    setSaving(row.key); setError(""); setNotice("");
    try {
      const saved = await saveBudget(month, scope, row.key.split(":")[1], value);
      setPlans((current) => [...current.filter((p) => !(p.scope === saved.scope && p.category === saved.category)), saved]);
      setDrafts((current) => ({ ...current, [row.key]: String(saved.amount) }));
      setNotice(`Bajeti ya ${row.label} imehifadhiwa.`);
      setEditingKey("");
    } catch (e) { setError((e as Error).message); }
    finally { setSaving(""); }
  }

  return (
    <div className="budget-page" style={{ display: "grid", gap: 14, paddingBottom: 28 }}>
      <style>{`
        .budget-page>header{padding:14px 16px;border-radius:14px;background:linear-gradient(135deg,#eff6ff,#ffffff);border-left:5px solid #0f766e;box-shadow:0 3px 12px rgba(15,42,92,.08)}
        .budget-page>header h2{color:#0b2a5b!important;font-size:22px;font-weight:900;letter-spacing:.1px}
        .budget-page>header .hint{color:#475569!important}
        .budget-switch{display:flex;gap:8px;padding:5px;border-radius:14px;background:var(--surface-2,#f1f5f9)}
        .budget-switch button{flex:1;border:0;border-radius:10px;padding:11px 8px;background:transparent;color:var(--ink-2,#475569);font-weight:800}
        .budget-switch button.active{background:var(--surface,#fff);color:var(--ink-1,#172033);box-shadow:0 2px 8px #00000012}
        .budget-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}
        .budget-summary>div{min-width:0;padding:13px;border:1px solid var(--line,#e2e8f0);border-radius:14px;background:var(--surface,#fff)}
        .budget-summary small{display:block;color:var(--muted,#64748b);font-size:11px;margin-bottom:7px}
        .budget-summary strong{font-size:clamp(13px,3.4vw,19px);overflow-wrap:anywhere}
        .budget-row{padding:14px;border:1px solid var(--line,#e2e8f0);border-radius:15px;background:var(--surface,#fff);display:grid;gap:10px}
        .budget-row-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
        .budget-row-top b{font-size:14px}
        .budget-track{height:8px;border-radius:99px;background:var(--surface-2,#e2e8f0);overflow:hidden}
        .budget-track span{display:block;height:100%;border-radius:99px;background:#16a34a}
        .budget-row.over .budget-track span{background:#dc2626}
        .budget-edit{display:flex;gap:8px;align-items:center}
        .budget-edit input{width:100%;min-width:0;padding:10px;border:1px solid var(--line,#cbd5e1);border-radius:10px;background:var(--surface,#fff);color:var(--ink-1,#172033)}
        .budget-edit button.secondary{background:var(--surface-2,#e2e8f0);color:var(--ink-1,#172033)}
        .budget-edit button{border:0;border-radius:10px;padding:10px 13px;background:var(--accent,#f97316);color:white;font-weight:800;white-space:nowrap}
        .budget-meta{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--muted,#64748b)}
        @media(max-width:420px){.budget-summary{grid-template-columns:1fr 1fr}.budget-summary>div:last-child{grid-column:span 2}}
      `}</style>
      <header>
        <h2 style={{ margin: "0 0 4px" }}>Bajeti</h2>
        <p className="hint" style={{ margin: 0 }}>Panga matumizi ya biashara na binafsi kwa kila mwezi. Kipindi: <b>{month}</b></p>
      </header>
      <div className="budget-switch" role="tablist" aria-label="Aina ya bajeti">
        <button className={scope === "business" ? "active" : ""} onClick={() => setScope("business")} role="tab" aria-selected={scope === "business"}>🏢 Biashara</button>
        <button className={scope === "personal" ? "active" : ""} onClick={() => setScope("personal")} role="tab" aria-selected={scope === "personal"}>👤 Binafsi</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      <section className="budget-summary">
        <div><small>Bajeti iliyopangwa</small><strong>{money(totalTarget)}</strong></div>
        <div><small>Zilizotumika</small><strong>{money(totalActual)}</strong></div>
        <div><small>{remaining >= 0 ? "Salio la bajeti" : "Umezidisha kwa"}</small><strong style={{ color: remaining >= 0 ? "#16a34a" : "#dc2626" }}>{money(Math.abs(remaining))}</strong></div>
      </section>
      {loading ? <p className="hint">Inapakia bajeti na matumizi halisi...</p> : (
        <>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
            <b>{scope === "business" ? "Bajeti ya biashara" : "Bajeti binafsi"}</b>
            <small className="hint">TSh · Kwa mwezi</small>
          </div>
          {rows.map((row) => (
            <section key={row.key} className={"budget-row" + (row.target > 0 && row.actual > row.target ? " over" : "")}>
              <div className="budget-row-top"><b>{row.icon} {row.label}</b><strong>{row.target > 0 ? `${Math.min(999, row.percent).toFixed(0)}%` : "Haijawekwa"}</strong></div>
              <div className="budget-meta"><span>Imetumika: <b>{money(row.actual)}</b></span><span>Lengo: <b>{money(row.target)}</b></span></div>
              <div className="budget-track"><span style={{ width: `${Math.min(100, row.percent)}%` }} /></div>
              <div className="budget-meta"><span style={{ color: row.remaining < 0 ? "#dc2626" : "#16a34a" }}>{row.remaining < 0 ? "Imevuka bajeti" : "Inayobaki"}: <b>{money(Math.abs(row.remaining))}</b></span><span>{row.target > 0 ? `${row.percent.toFixed(1)}% imetumika` : "Weka kiasi cha bajeti"}</span></div>
              {editingKey === row.key ? (
                <div className="budget-edit">
                  <input type="number" inputMode="numeric" min="0" step="1" autoFocus value={drafts[row.key] ?? (row.target ? String(row.target) : "")} onChange={(e) => setDrafts((current) => ({ ...current, [row.key]: e.target.value }))} placeholder="Weka bajeti ya TSh" aria-label={`Bajeti ya ${row.label}`} />
                  <button type="button" disabled={saving === row.key} onClick={() => save(row)}>{saving === row.key ? "Inahifadhi..." : "Hifadhi"}</button>
                  <button type="button" className="secondary" disabled={saving === row.key} onClick={() => { setEditingKey(""); setDrafts((current) => ({ ...current, [row.key]: String(row.target) })); }}>✕</button>
                </div>
              ) : (
                <div className="budget-edit">
                  <button type="button" className={row.target > 0 ? "secondary" : ""} onClick={() => { setEditingKey(row.key); setError(""); setNotice(""); }}>
                    {row.target > 0 ? "✏️ Hariri bajeti" : "+ Weka bajeti"}
                  </button>
                </div>
              )}
            </section>
          ))}
          <p className="hint" style={{ fontSize: 12, margin: 0 }}>Matumizi halisi yanakusanywa kutoka kwenye rekodi za Service, Matairi, Bima, TRA, Maegesho, Wrong Parking, Police Fine, madeni na Matumizi Binafsi. Kipengele cha “Matumizi mengine” hakijumuishi rekodi ambazo hazijaingizwa kwenye mfumo.</p>
        </>
      )}
    </div>
  );
}
