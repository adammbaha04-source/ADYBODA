import { useEffect, useMemo, useState, type FormEvent } from "react";
import { createAsset, deleteAsset, listAssets, listVehicles, updateAsset, type AssetPayload } from "./api";
import type { AssetRecord, Vehicle } from "./types";
import "./assets-page.css";
import AppDialog from "./AppDialog";

const money = (value: number) => new Intl.NumberFormat("sw-TZ", { style: "currency", currency: "TZS", maximumFractionDigits: 0 }).format(value || 0);
const today = () => new Date().toISOString().slice(0, 10);
const CATEGORY: Record<AssetRecord["category"], string> = {
  vehicle: "Chombo", equipment: "Vifaa", property: "Majengo / Ardhi", other: "Mali nyingine",
};

export default function AssetsPage() {
  const [assets, setAssets] = useState<AssetRecord[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [name, setName] = useState("");
  const [category, setCategory] = useState<AssetRecord["category"]>("vehicle");
  const [vehicle, setVehicle] = useState("");
  const [assetCode, setAssetCode] = useState("");
  const [date, setDate] = useState(today());
  const [cost, setCost] = useState("");
  const [residual, setResidual] = useState("0");
  const [life, setLife] = useState("60");
  const [method, setMethod] = useState<AssetRecord["depreciation_method"]>("straight_line");

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      const [a, v] = await Promise.all([listAssets(), listVehicles()]);
      setAssets(a);
      setVehicles(v);
    } catch (e) {
      setError((e as Error).message || "Imeshindikana kupakia mali.");
    } finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); }, []);

  const nonVehicleAssets = useMemo(() => assets.filter(a => a.category !== "vehicle"), [assets]);
  const totals = useMemo(() => {
    const other = nonVehicleAssets.filter(a => a.status === "active").reduce((s, a) => ({
      cost: s.cost + a.acquisition_cost, book: s.book + a.book_value, count: s.count + 1,
    }), { cost: 0, book: 0, count: 0 });
    const fleet = vehicles.reduce((s, v) => ({
      book: s.book + (v.market_value || 0),
      count: s.count + 1,
    }), { book: 0, count: 0 });
    return { cost: other.cost, book: other.book + fleet.book, count: other.count + fleet.count };
  }, [nonVehicleAssets, vehicles]);

  function reset() {
    setEditing(null); setFormOpen(false); setName(""); setCategory("vehicle"); setVehicle(""); setAssetCode("");
    setDate(today()); setCost(""); setResidual("0"); setLife("60"); setMethod("straight_line");
  }
  function startNew() {
    reset(); setError(""); setMessage(""); setFormOpen(true);
  }
  function startEdit(a: AssetRecord) {
    setEditing(a.id); setName(a.name); setCategory(a.category); setVehicle(a.vehicle ? String(a.vehicle) : "");
    setAssetCode(a.asset_code); setDate(a.acquisition_date); setCost(String(a.acquisition_cost));
    setResidual(String(a.residual_value)); setLife(a.useful_life_months ? String(a.useful_life_months) : "");
    setMethod(a.depreciation_method); setMessage(""); setFormOpen(true);
  }
  async function save(e: FormEvent) {
    e.preventDefault(); setError(""); setMessage("");
    if (!name.trim() || !date || Number(cost) <= 0 || Number(residual) < 0 || Number(residual) > Number(cost)) {
      setError("Kagua jina, tarehe na thamani za mali. Gharama lazima iwe zaidi ya sifuri na residual isiizidi gharama.");
      return;
    }
    if (method === "straight_line" && Number(life) <= 0) {
      setError("Weka muda wa matumizi kwa miezi zaidi ya sifuri.");
      return;
    }
    const payload: AssetPayload = {
      name: name.trim(), category, vehicle: category === "vehicle" && vehicle ? Number(vehicle) : null,
      asset_code: assetCode.trim(), acquisition_date: date, acquisition_cost: Number(cost),
      residual_value: Number(residual), useful_life_months: method === "straight_line" ? Number(life) : null,
      depreciation_method: method,
    };
    setSaving(true);
    try {
      if (editing) await updateAsset(editing, payload); else await createAsset(payload);
      setMessage(editing ? "Taarifa za mali zimeboreshwa." : "Mali imehifadhiwa kwenye daftari.");
      reset(); await refresh();
    } catch (e) { setError((e as Error).message || "Imeshindikana kuhifadhi mali."); }
    finally { setSaving(false); }
  }
  async function dispose(a: AssetRecord) {
    const disposedDate = window.prompt("Weka tarehe mali ilipouzwa/kuondolewa (YYYY-MM-DD):", today());
    if (!disposedDate) return;
    try {
      await updateAsset(a.id, { status: "disposed", disposed_date: disposedDate });
      setMessage("Mali imewekwa kuwa imeondolewa.");
      await refresh();
    } catch (e) { setError((e as Error).message || "Imeshindikana kubadili hali ya mali."); }
  }
  async function remove(a: AssetRecord) {
    if (!window.confirm(`Una uhakika unataka kufuta rekodi ya mali: ${a.name}? Kitendo hiki hakiwezi kutenguliwa.`)) return;
    try { await deleteAsset(a.id); setMessage("Rekodi imefutwa."); await refresh(); }
    catch (e) { setError((e as Error).message || "Imeshindikana kufuta rekodi."); }
  }

  return <main className="assets-page">
    <header className="assets-heading">
      <div><span className="assets-eyebrow">ADYBAJAJI • FINANCIAL FOUNDATION</span><h1>Daftari la Mali</h1>
        <p>Magari huingia moja kwa moja kwa thamani ya sasa sokoni unayojaza kwenye fomu ya gari. Mali nyingine huhesabiwa kwa thamani yake ya kihasibu.</p></div>
    </header>
    <section className="assets-summary">
      <article><span>Mali hai</span><strong>{totals.count}</strong><small>Idadi ya rekodi</small></article>
      <article><span>Thamani ya mali nyingine</span><strong>{money(totals.cost)}</strong><small>Gharama ya ununuzi</small></article>
      <article><span>Jumla ya thamani ya mali</span><strong>{money(totals.book)}</strong><small>Magari kwa bei ya soko + mali nyingine baada ya depreciation</small></article>
    </section>
    <button type="button" className="assets-primary" onClick={startNew}>+ Sajili mali mpya</button>
    {formOpen && <AppDialog title={editing ? "Hariri mali" : "Sajili mali mpya"} onClose={reset} size="large">
    <section className="assets-form-card">
      <div className="assets-section-title"><div><p>Weka thamani halisi ya ununuzi; usitumie makadirio yasiyothibitishwa.</p></div>
        {editing && <button type="button" className="assets-quiet" onClick={reset}>Ghairi kuhariri</button>}</div>
      <form className="assets-form" onSubmit={save}>
        <label>Jina la mali<input value={name} onChange={e => setName(e.target.value)} placeholder="Mf. Bajaj TVS, Generator" required maxLength={120}/></label>
        <label>Aina ya mali<select value={category} onChange={e => { setCategory(e.target.value as AssetRecord["category"]); setVehicle(""); }}>
          {Object.entries(CATEGORY).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {category === "vehicle" && <label>Unganisha na chombo kilichopo<select value={vehicle} onChange={e => setVehicle(e.target.value)} required>
          <option value="">Chagua chombo kilichopo...</option>{vehicles.map(v => <option key={v.id} value={v.id}>{v.name} ({v.vehicle_type})</option>)}</select></label>}
        <label>Namba ya mali (hiari)<input value={assetCode} onChange={e => setAssetCode(e.target.value)} placeholder="Asset ID / registration"/></label>
        <label>Tarehe ya kununua<input type="date" value={date} onChange={e => setDate(e.target.value)} required/></label>
        <label>Gharama ya ununuzi (TSh)<input type="number" min="1" step="1" value={cost} onChange={e => setCost(e.target.value)} required/></label>
        <label>Thamani ya mwisho / Residual (TSh)<input type="number" min="0" step="1" value={residual} onChange={e => setResidual(e.target.value)} required/></label>
        <label>Njia ya depreciation<select value={method} onChange={e => setMethod(e.target.value as AssetRecord["depreciation_method"])}>
          <option value="straight_line">Straight line</option><option value="none">Hakuna depreciation</option></select></label>
        {method === "straight_line" && <label>Muda wa matumizi (miezi)<input type="number" min="1" step="1" value={life} onChange={e => setLife(e.target.value)} required/></label>}
        <div className="assets-form-actions"><button type="submit" disabled={saving}>{saving ? "Inahifadhi..." : editing ? "Hifadhi mabadiliko" : "Sajili mali"}</button></div>
      </form>
      {error && <p className="assets-error" role="alert">{error}</p>}
      {message && <p className="assets-message" role="status">{message}</p>}
    </section>
    </AppDialog>}
    <section className="assets-list-card">
      <div className="assets-section-title"><div><h2>Magari ya biashara</h2><p>Thamani hii inasasishwa moja kwa moja kila unapohifadhi au kuhariri gari kwenye sehemu ya Vehicles.</p></div></div>
      {vehicles.length === 0 ? <p className="assets-empty">Hakuna gari lililosajiliwa bado.</p> :
        <div className="assets-table-wrap"><table className="assets-table"><thead><tr><th>Chombo</th><th>Aina</th><th>Rangi</th><th>Thamani ya sasa sokoni</th></tr></thead>
          <tbody>{vehicles.map(v => <tr key={v.id}><td><b>{v.name}</b></td><td>{v.vehicle_type}</td><td>{v.colour || "—"}</td><td>{v.market_value ? money(v.market_value) : <span className="assets-status-disposed">Haijawekwa</span>}</td></tr>)}</tbody></table></div>}
    </section>
    <section className="assets-list-card">
      <div className="assets-section-title"><div><h2>Mali nyingine zilizosajiliwa</h2><p>Book value huhesabiwa kwa straight-line depreciation kulingana na tarehe ya ununuzi. Magari yameonyeshwa hapo juu na hayahesabiwi mara mbili.</p></div></div>
      {loading ? <p>Inapakia mali...</p> : nonVehicleAssets.length === 0 ? <p className="assets-empty">Hakuna mali nyingine zilizosajiliwa.</p> :
        <div className="assets-table-wrap"><table className="assets-table"><thead><tr><th>Mali</th><th>Aina</th><th>Tarehe</th><th>Gharama</th><th>Book value</th><th>Hali</th><th>Vitendo</th></tr></thead>
          <tbody>{nonVehicleAssets.map(a => <tr key={a.id}><td><b>{a.name}</b><small>{a.vehicle_name || a.asset_code || "—"}</small></td>
            <td>{CATEGORY[a.category]}</td><td>{a.acquisition_date}</td><td>{money(a.acquisition_cost)}</td><td>{money(a.book_value)}</td>
            <td><span className={a.status === "active" ? "assets-status-active" : "assets-status-disposed"}>{a.status === "active" ? "Hai" : "Imeondolewa"}</span></td>
            <td><div className="assets-row-actions"><button type="button" onClick={() => startEdit(a)}>Hariri</button>
              {a.status === "active" && <button type="button" onClick={() => void dispose(a)}>Ondoa</button>}
              <button type="button" className="danger" onClick={() => void remove(a)}>Futa</button></div></td>
          </tr>)}</tbody></table></div>}
    </section>
    <p className="assets-note">Muhimu: Asset Register haiundi deni wala matumizi mapya. Gharama za service, matairi, bima na malipo zinaendelea kurekodiwa kwenye sehemu zake za sasa. Book value ni thamani ya kihasibu ya makadirio kwa depreciation; si bei ya soko.</p>
  </main>;
}
