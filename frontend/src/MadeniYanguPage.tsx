import React, { useCallback, useEffect, useState } from "react";
import "./MadeniYanguPage.css";

type DebtStatus = "unpaid" | "partial" | "paid";

interface Payment {
  id: number;
  amount: number;
  paid_on: string;
  note: string;
}

interface Debt {
  id: number;
  creditor: string;
  vehicle_plate: string;
  category: string;
  description: string;
  amount: number;
  date_incurred: string;
  due_date: string | null;
  payments: Payment[];
  paid_total: number;
  balance: number;
  status: DebtStatus;
  is_overdue: boolean;
}

interface Summary {
  total: number;
  paid: number;
  balance: number;
  pending_count: number;
  overdue_count: number;
  by_category: Record<string, { total: number; balance: number; count: number }>;
}

const CATEGORIES: Record<string, { label: string; icon: string; color: string }> = {
  service: { label: "Service", icon: "🔧", color: "#2563eb" },
  fundi: { label: "Fundi", icon: "⚙️", color: "#dc2626" },
  vifaa: { label: "Vifaa", icon: "🛠️", color: "#7c3aed" },
};

const STATUS_LABEL: Record<DebtStatus, string> = {
  unpaid: "Haijalipwa",
  partial: "Imelipwa sehemu",
  paid: "Imelipwa",
};

const fmt = (n: number) => `TSh ${n.toLocaleString("en-US")}`;
const today = () => new Date().toISOString().slice(0, 10);

interface Props {
  apiBase?: string;
  getAuthHeaders: () => Record<string, string>;
}

export default function MadeniYanguPage({ apiBase = "/api", getAuthHeaders }: Props) {
  const [debts, setDebts] = useState<Debt[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [filter, setFilter] = useState<string>("all");
  const [payingDebt, setPayingDebt] = useState<Debt | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [error, setError] = useState("");

  const request = useCallback(
    (path: string, init: RequestInit = {}) =>
      fetch(`${apiBase}${path}`, {
        ...init,
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      }),
    [apiBase, getAuthHeaders]
  );

  const load = useCallback(async () => {
    try {
      const [dRes, sRes] = await Promise.all([
        request("/personal-debts/"),
        request("/personal-debts/summary/"),
      ]);
      if (!dRes.ok || !sRes.ok) throw new Error("Imeshindikana kupakia madeni.");
      const dData = await dRes.json();
      setDebts(Array.isArray(dData) ? dData : dData.results);
      setSummary(await sRes.json());
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [request]);

  useEffect(() => {
    load();
  }, [load]);

  const visible = debts
    .filter((d) => filter === "all" || d.category === filter)
    .sort((a, b) => Number(b.balance > 0) - Number(a.balance > 0));

  return (
    <div className="madeni-page">
      <header className="madeni-header">
        <h1>Madeni Yangu</h1>
        <p>Simamia madeni yako kwa urahisi</p>
      </header>

      {error && <div className="madeni-error">{error}</div>}

      {summary && (
        <section className="madeni-hero">
          <div className="hero-main">
            <span>Jumla ya Madeni</span>
            <strong>{fmt(summary.total)}</strong>
            <small>Madeni {debts.length}</small>
          </div>
          <div className="hero-side">
            <div>
              <span>Yamelipwa</span>
              <strong>{fmt(summary.paid)}</strong>
            </div>
            <div>
              <span>Yaliyobaki</span>
              <strong>{fmt(summary.balance)}</strong>
            </div>
          </div>
        </section>
      )}

      {summary && (
        <section className="madeni-alerts">
          <div className="alert alert-red">
            <span>Yaliyochelewa</span>
            <strong>{summary.overdue_count}</strong>
          </div>
          <div className="alert alert-amber">
            <span>Yanasubiri kulipwa</span>
            <strong>{summary.pending_count}</strong>
          </div>
        </section>
      )}

      <section>
        <h2 className="section-title">Aina za Madeni</h2>
        <div className="category-grid">
          {Object.entries(CATEGORIES).map(([key, cat]) => {
            const c = summary?.by_category[key];
            return (
              <button
                key={key}
                className={`category-card ${filter === key ? "active" : ""}`}
                style={{ borderColor: cat.color }}
                onClick={() => setFilter(filter === key ? "all" : key)}
              >
                <span className="cat-icon" style={{ background: cat.color }}>
                  {cat.icon}
                </span>
                <span className="cat-name">{cat.label}</span>
                <span className="cat-amount">{fmt(c?.balance ?? 0)}</span>
                <span className="cat-count">{c?.count ?? 0} madeni</span>
              </button>
            );
          })}
        </div>
      </section>

      <section>
        <div className="list-head">
          <h2 className="section-title">
            {filter === "all" ? "Madeni Yote" : CATEGORIES[filter].label}
          </h2>
          {filter !== "all" && (
            <button className="link-btn" onClick={() => setFilter("all")}>
              Onyesha yote
            </button>
          )}
        </div>

        {visible.length === 0 && <p className="empty">Hakuna deni kwenye kundi hili.</p>}

        {visible.map((d) => (
          <article key={d.id} className="debt-card">
            <div className="debt-top">
              <div>
                <strong>{d.creditor}</strong>
                <small>
                  {CATEGORIES[d.category]?.label ?? d.category}
                  {d.vehicle_plate && ` • ${d.vehicle_plate}`}
                  {d.description && ` • ${d.description}`}
                </small>
                <small>Tarehe: {d.date_incurred}</small>
                {d.due_date && <small>Mwisho: {d.due_date}</small>}
              </div>
              <div className="debt-amount">
                <strong>{fmt(d.balance)}</strong>
                <span className={`pill pill-${d.status}`}>{STATUS_LABEL[d.status]}</span>
                {d.is_overdue && <span className="pill pill-overdue">Imechelewa</span>}
              </div>
            </div>
            <div className="debt-bottom">
              <small>
                Jumla {fmt(d.amount)} • Imelipwa {fmt(d.paid_total)}
              </small>
              {d.balance > 0 && (
                <button className="pay-btn" onClick={() => setPayingDebt(d)}>
                  Lipa Sasa
                </button>
              )}
            </div>
          </article>
        ))}
      </section>

      <button className="add-btn" onClick={() => setShowAdd(true)}>
        + Ongeza Deni Jipya
      </button>

      {payingDebt && (
        <PayModal
          debt={payingDebt}
          onClose={() => setPayingDebt(null)}
          onSubmit={async (body) => {
            const res = await request(`/personal-debts/${payingDebt.id}/pay/`, {
              method: "POST",
              body: JSON.stringify(body),
            });
            if (!res.ok) throw new Error(await readError(res));
            setPayingDebt(null);
            load();
          }}
        />
      )}

      {showAdd && (
        <AddModal
          onClose={() => setShowAdd(false)}
          onSubmit={async (body) => {
            const res = await request("/personal-debts/", {
              method: "POST",
              body: JSON.stringify(body),
            });
            if (!res.ok) throw new Error(await readError(res));
            setShowAdd(false);
            load();
          }}
        />
      )}
    </div>
  );
}

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (body.detail) return body.detail;
    return Object.values(body).flat().join(" ");
  } catch {
    return "Kitu kimeenda vibaya. Jaribu tena.";
  }
}

function PayModal({
  debt,
  onClose,
  onSubmit,
}: {
  debt: Debt;
  onClose: () => void;
  onSubmit: (body: { amount: number; paid_on: string; note: string }) => Promise<void>;
}) {
  const [amount, setAmount] = useState(String(debt.balance));
  const [paidOn, setPaidOn] = useState(today());
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      await onSubmit({ amount: Number(amount), paid_on: paidOn, note });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`Lipa: ${debt.creditor}`} onClose={onClose}>
      <p className="modal-hint">Deni lililobaki: {fmt(debt.balance)}</p>
      <label>
        Kiasi (TSh)
        <input type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} />
      </label>
      <label>
        Tarehe ya malipo
        <input type="date" value={paidOn} onChange={(e) => setPaidOn(e.target.value)} />
      </label>
      <label>
        Maelezo
        <input value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      {err && <div className="madeni-error">{err}</div>}
      <button className="submit-btn" disabled={busy} onClick={submit}>
        {busy ? "Inahifadhi..." : "Thibitisha Malipo"}
      </button>
    </Modal>
  );
}

function AddModal({
  onClose,
  onSubmit,
}: {
  onClose: () => void;
  onSubmit: (body: Record<string, string | number>) => Promise<void>;
}) {
  const [form, setForm] = useState({
    creditor: "",
    category: "fundi",
    vehicle_plate: "",
    description: "",
    amount: "",
    date_incurred: today(),
    due_date: "",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [key]: e.target.value });

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      await onSubmit({
        ...form,
        amount: Number(form.amount),
        due_date: form.due_date || null,
      } as unknown as Record<string, string | number>);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Ongeza Deni Jipya" onClose={onClose}>
      <label>
        Mdai (fundi/muuzaji)
        <input value={form.creditor} onChange={set("creditor")} />
      </label>
      <label>
        Aina
        <select value={form.category} onChange={set("category")}>
          {Object.entries(CATEGORIES).map(([k, c]) => (
            <option key={k} value={k}>
              {c.label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Gari (si lazima)
        <input value={form.vehicle_plate} onChange={set("vehicle_plate")} />
      </label>
      <label>
        Maelezo
        <input value={form.description} onChange={set("description")} />
      </label>
      <label>
        Kiasi (TSh)
        <input type="number" min={1} value={form.amount} onChange={set("amount")} />
      </label>
      <label>
        Tarehe ya deni
        <input type="date" value={form.date_incurred} onChange={set("date_incurred")} />
      </label>
      <label>
        Tarehe ya mwisho ya kulipa (si lazima)
        <input type="date" value={form.due_date} onChange={set("due_date")} />
      </label>
      {err && <div className="madeni-error">{err}</div>}
      <button className="submit-btn" disabled={busy || !form.creditor || !form.amount} onClick={submit}>
        {busy ? "Inahifadhi..." : "Hifadhi Deni"}
      </button>
    </Modal>
  );
}

function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="close-btn" onClick={onClose} aria-label="Funga">
            ×
          </button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}
