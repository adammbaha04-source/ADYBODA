import { useEffect, useState, type FormEvent } from "react";
import { request } from "./api";
import { tsh } from "./format";
import "./financial-position.css";
import AppDialog from "./AppDialog";

type Snapshot = { id: number; as_of_date: string; cash_balance: number; note: string };
type Summary = {
  as_of: string; cash_balance: number | null; cash_snapshot_date: string | null;
  fixed_assets_book_value: number; total_assets: number | null;
  current_liabilities: number; non_current_liabilities: number; unknown_maturity_liabilities: number;
  total_liabilities: number; owner_equity: number | null; current_assets: number | null;
  current_ratio: number | null; working_capital: number | null; debt_to_asset_ratio: number | null;
  asset_register_complete: boolean; vehicles_missing_asset_register: number;
  status: string; limitations: string[];
};

const today = () => new Date().toISOString().slice(0, 10);
const money = (n: number | null) => n === null ? "Taarifa hazitoshi" : tsh(n);

export default function FinancialPositionPage() {
  const [date, setDate] = useState(today());
  const [cash, setCash] = useState("");
  const [note, setNote] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [cashDialogOpen, setCashDialogOpen] = useState(false);

  async function refresh() {
    setLoading(true); setError("");
    try {
      const [s, h] = await Promise.all([
        request<Summary>(`/financial-position/summary/?as_of=${date}`),
        request<Snapshot[]>("/financial-position/"),
      ]);
      setSummary(s); setSnapshots(h);
      const selected = h.find(x => x.as_of_date === date);
      setCash(selected ? String(selected.cash_balance) : "");
      setNote(selected?.note ?? "");
    } catch (e) { setError((e as Error).message || "Imeshindikana kupakia taarifa za fedha."); }
    finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); }, [date]);

  async function save(e: FormEvent) {
    e.preventDefault(); setError(""); setMessage("");
    if (!date || cash.trim() === "" || !Number.isSafeInteger(Number(cash)) || Number(cash) < 0) {
      setError("Weka tarehe na salio sahihi la fedha kwa TSh.");
      return;
    }
    setSaving(true);
    try {
      const existing = snapshots.find(x => x.as_of_date === date);
      if (existing) {
        await request(`/financial-position/${existing.id}/`, { method: "PATCH", body: JSON.stringify({ cash_balance: Number(cash), note }) });
      } else {
        await request("/financial-position/", { method: "POST", body: JSON.stringify({ as_of_date: date, cash_balance: Number(cash), note }) });
      }
      setMessage("Salio limehifadhiwa.");
      setCashDialogOpen(false);
      await refresh();
    } catch (e) { setError((e as Error).message || "Imeshindikana kuhifadhi salio."); }
    finally { setSaving(false); }
  }

  return <main className="financial-position-page">
    <header className="fp-heading"><div><span className="fp-eyebrow">ADYBAJAJI • FINANCIAL POSITION</span><h1>Hali ya Fedha na Mali</h1>
      <p>Angalia mali, madeni na mtaji wa biashara kwa tarehe uliyochagua.</p></div></header>
    <button type="button" className="fp-action" onClick={() => setCashDialogOpen(true)}>+ Rekodi / Hariri salio la fedha</button>
    {cashDialogOpen && <AppDialog title="Rekodi salio la fedha" onClose={() => setCashDialogOpen(false)}>
    <section className="fp-form-card">
      <div><p>Weka jumla ya fedha zote za biashara kwa pamoja: cash, benki na mobile money.</p></div>
      <form onSubmit={save} className="fp-form">
        <label>Tarehe<input type="date" value={date} onChange={e => setDate(e.target.value)} required /></label>
        <label>Salio lote (TSh)<input type="number" min="0" step="1" value={cash} onChange={e => setCash(e.target.value)} placeholder="Mfano 2500000" required /></label>
        <label className="fp-note">Maelezo (si lazima)<input value={note} onChange={e => setNote(e.target.value)} maxLength={300} placeholder="Maelezo ya salio" /></label>
        <button type="submit" disabled={saving}>{saving ? "Inahifadhi..." : "Hifadhi salio"}</button>
      </form>
      {error && <p className="fp-error">{error}</p>}
    </section>
    </AppDialog>}
    {message && <p className="fp-success">{message}</p>}
    <section className="fp-summary">
      <div className="fp-section-head"><div><h2>Muhtasari wa Financial Position</h2><p>Tarehe: {date}</p></div><button type="button" onClick={() => void refresh()}>Onyesha upya</button></div>
      {loading ? <p>Inapakia taarifa...</p> : summary && <>
        <div className="fp-grid">
          <article><span>Fedha zilizopo</span><strong>{money(summary.cash_balance)}</strong><small>{summary.cash_snapshot_date ? `Salio la ${summary.cash_snapshot_date}` : "Hakuna salio lililorekodiwa"}</small></article>
          <article><span>Mali zisizo fedha (book value)</span><strong>{money(summary.fixed_assets_book_value)}</strong><small>Asset Register</small></article>
          <article><span>Jumla ya mali</span><strong>{money(summary.total_assets)}</strong><small>Fedha + mali zilizosajiliwa</small></article>
          <article><span>Jumla ya madeni</span><strong>{money(summary.total_liabilities)}</strong><small>Personal Debts zilizobaki</small></article>
          <article><span>Mtaji wa mmiliki (Equity)</span><strong>{money(summary.owner_equity)}</strong><small>Mali pungufu madeni</small></article>
          <article><span>Current liabilities</span><strong>{money(summary.current_liabilities)}</strong><small>Yanayodaiwa ndani ya miezi 12</small></article>
          <article><span>Working Capital</span><strong>{money(summary.working_capital)}</strong><small>Current assets − current liabilities</small></article>
          <article><span>Current Ratio</span><strong>{summary.current_ratio === null ? "Taarifa hazitoshi" : `${summary.current_ratio.toFixed(2)} : 1`}</strong><small>Current assets ÷ current liabilities</small></article>
          <article><span>Debt-to-Asset Ratio</span><strong>{summary.debt_to_asset_ratio === null ? "Taarifa hazitoshi" : `${summary.debt_to_asset_ratio.toFixed(1)}%`}</strong><small>Madeni ÷ jumla ya mali</small></article>
        </div>
        <div className="fp-notice"><b>{summary.status === "complete" ? "Taarifa zimekamilika kwa vyanzo vilivyopo" : "Taarifa bado hazijakamilika"}</b>
          <ul>{summary.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      </>}
    </section>
    <section className="fp-history"><h2>Historia ya salio la fedha</h2>
      {snapshots.length ? <div className="fp-table-wrap"><table><thead><tr><th>Tarehe</th><th>Salio (TSh)</th><th>Maelezo</th></tr></thead><tbody>{snapshots.map(s => <tr key={s.id}><td>{s.as_of_date}</td><td>{money(s.cash_balance)}</td><td>{s.note || "—"}</td></tr>)}</tbody></table></div> : <p>Hakuna rekodi za salio bado.</p>}
    </section>
  </main>;
}
