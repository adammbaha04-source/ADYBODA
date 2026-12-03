import React, { useCallback, useEffect, useMemo, useState } from "react";
import { request } from "./api";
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

interface Props {
  /** Shown above the title on the category list only (e.g. the Debt tab navigation). */
  header?: React.ReactNode;
}

const CATEGORIES = [
  { key: "service", label: "Madeni ya Service", sub: "Matengenezo na huduma za Bajaj", tile: "mn-tile-blue", icon: "🔧" },
  { key: "serikali", label: "Malipo ya Serikali", sub: "TRA, Bima, LATRA, Maegesho na Wrong Parking", tile: "mn-tile-green", icon: "🏛️" },
  { key: "fundi", label: "Madeni ya Fundi", sub: "Huduma za fundi na urekebishaji", tile: "mn-tile-orange", icon: "👷" },
  { key: "mengineyo", label: "Madeni Mengineyo", sub: "Madeni mengineyo yote", tile: "mn-tile-purple", icon: "💬" },
];

// Taasisi za serikali zinazoonekana kwenye design
const INSTITUTIONS = [
  { name: "TRA", cls: "mn-chip-tra" },
  { name: "Bima", cls: "mn-chip-bima" },
  { name: "LATRA", cls: "mn-chip-latra" },
  { name: "Maegesho", cls: "mn-chip-park" },
  { name: "Wrong Parking", cls: "mn-chip-noparking" },
];

const fmt = (n: number) => `TSh ${n.toLocaleString("en-US")}`;
const today = () => new Date().toISOString().slice(0, 10);
// yyyy-mm-dd -> dd-mm-yyyy, kama kwenye design
const fmtDate = (iso: string) => {
  const [y, m, d] = iso.split("-");
  return `${d}-${m}-${y}`;
};
const plural = (n: number) => (n === 1 || n === 0 ? "deni" : "madeni");

export default function MadeniYanguPage({ header }: Props) {
  const [debts, setDebts] = useState<Debt[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [paying, setPaying] = useState<Debt | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [d, s] = await Promise.all([
        request<Debt[] | { results: Debt[] }>("/personal-debts/"),
        request<Summary>("/personal-debts/summary/"),
      ]);
      setDebts(Array.isArray(d) ? d : d.results);
      setSummary(s);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Madeni yenye salio, yaliyopangwa kwa tarehe ya mwisho ya karibu kwanza
  const unpaid = useMemo(
    () =>
      debts
        .filter((d) => d.balance > 0)
        .sort((a, b) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999")),
    [debts]
  );

  const nextDue = unpaid.find((d) => d.due_date)?.due_date ?? null;
  const overdueCount = summary?.overdue_count ?? 0;

  // Rekodi zote za aina iliyochaguliwa (zilizolipwa na ambazo hazijalipwa), mpya kwanza
  const inCategory = active
    ? debts
        .filter((d) => d.category === active)
        .sort((a, b) => b.date_incurred.localeCompare(a.date_incurred))
    : [];
  const categoryBalance = inCategory.reduce((sum, d) => sum + d.balance, 0);

  // Majina ya safu kwa kila aina: [kifaa/maelezo, muuzaji/mdai]
  const HEAD: Record<string, [string, string]> = {
    service: ["Kifaa", "Muuzaji"],
    serikali: ["Maelezo", "Taasisi"],
    fundi: ["Kazi", "Fundi"],
    mengineyo: ["Maelezo", "Mdai"],
  };

  const statusLabel = (d: Debt) => {
    if (d.is_overdue) return "Imechelewa";
    if (d.status === "paid") return "Imelipwa";
    if (d.status === "partial") return "Imelipwa sehemu";
    return "Haijalipwa";
  };
  const statusClass = (d: Debt) => {
    if (d.is_overdue) return "mn-pill-red";
    if (d.status === "paid") return "mn-pill-green";
    if (d.status === "partial") return "mn-pill-orange";
    return "mn-pill-blue";
  };

  const modals = (
    <>
      {paying && (
        <PayModal
          debt={paying}
          onClose={() => setPaying(null)}
          onSubmit={async (body) => {
            await request(`/personal-debts/${paying.id}/pay/`, {
              method: "POST",
              body: JSON.stringify(body),
            });
            setPaying(null);
            load();
          }}
        />
      )}

      {adding && (
        <AddModal
          onClose={() => setAdding(false)}
          onSubmit={async (body) => {
            await request("/personal-debts/", { method: "POST", body: JSON.stringify(body) });
            setAdding(false);
            load();
          }}
        />
      )}
    </>
  );

  // Ukurasa wa record ya aina moja. Hakuna tab hapa, ni "Rudi" tu.
  if (active) {
    const meta = CATEGORIES.find((c) => c.key === active);
    return (
      <div className="mn-madeni">
        <div className="mn-detail-head">
          <button className="mn-back" onClick={() => setActive(null)}>‹ Rudi</button>
          <h1 className="mn-detail-title">{meta?.label}</h1>
        </div>
        <p className="mn-detail-sub">{meta?.sub}</p>

        <div className="mn-detail-total">
          <span>Salio lililobaki</span>
          <strong>{fmt(categoryBalance)}</strong>
        </div>

        <div className="mn-tablewrap">
          <table className="mn-table">
            <thead>
              <tr>
                <th>Tarehe</th>
                <th>{HEAD[active][0]}</th>
                <th>Deni</th>
                <th>Hali</th>
                <th>{HEAD[active][1]}</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {inCategory.map((d) => (
                <tr key={d.id}>
                  <td>{fmtDate(d.date_incurred)}</td>
                  <td>{d.description || "-"}</td>
                  <td>{fmt(d.amount)}</td>
                  <td><i className={`mn-pill ${statusClass(d)}`}>{statusLabel(d)}</i></td>
                  <td>{d.creditor}</td>
                  <td>
                    {d.balance > 0 && (
                      <button className="mn-pay-small" onClick={() => setPaying(d)}>Lipa</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
            {inCategory.length > 0 && (
              <tfoot>
                <tr>
                  <td colSpan={2}>Jumla iliyobaki</td>
                  <td colSpan={4}><b>{fmt(categoryBalance)}</b></td>
                </tr>
              </tfoot>
            )}
          </table>
          {inCategory.length === 0 && <p className="mn-empty">Hakuna records kwenye kundi hili.</p>}
        </div>
        {modals}
      </div>
    );
  }

  // Orodha kuu ya Madeni Yangu. Tab za DebtPage zinaonekana hapa tu (kupitia `header`).
  return (
    <div className="mn-madeni">
      {header}

      <h1 className="mn-madeni-title">Madeni Yangu</h1>

      {error && <div className="mn-madeni-error">{error}</div>}

      {summary && (
        <section className="mn-hero">
          <div className="mn-hero-left">
            <span>Jumla ya Madeni</span>
            <strong>{fmt(summary.balance)}</strong>
            <em className="mn-hero-due">
              📅 Hadi: {nextDue ? fmtDate(nextDue) : "Hakuna tarehe"}
            </em>
          </div>
          <div className="mn-hero-wallet" aria-hidden>💳</div>
        </section>
      )}

      {summary && (
        <section className="mn-alerts">
          <div className={`mn-alert ${overdueCount > 0 ? "mn-alert-bad" : "mn-alert-ok"}`}>
            <span className="mn-alert-icon">{overdueCount > 0 ? "!" : "✓"}</span>
            <div>
              <small>Yaliyochelewa</small>
              <div className="mn-alert-row">
                <b className={overdueCount > 0 ? "mn-num-red" : ""}>{overdueCount}</b>
                <i className="mn-pill mn-pill-red">{overdueCount > 0 ? overdueCount : "Hakuna"}</i>
              </div>
            </div>
          </div>
          <div className="mn-alert mn-alert-warn">
            <span className="mn-alert-icon">⚠</span>
            <div>
              <small>Yanasubiri kulipwa</small>
              <div className="mn-alert-row">
                <b className="mn-num-orange">{summary.pending_count}</b>
                <i className="mn-pill mn-pill-orange">{fmt(summary.balance)}</i>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="mn-section-head">
        <h2>Aina za Madeni</h2>
        <span className="mn-section-line" />
      </div>

      <section className="mn-cats">
        {CATEGORIES.map((c) => {
          const t = summary?.by_category[c.key];
          const count = t?.count ?? 0;
          return (
            <button
              key={c.key}
              className={`mn-cat ${active === c.key ? "mn-cat-active" : ""}`}
              onClick={() => setActive(active === c.key ? null : c.key)}
            >
              <span className={`mn-cat-tile ${c.tile}`}>{c.icon}</span>
              <span className="mn-cat-body">
                <strong>{c.label}</strong>
                <small>{c.sub}</small>
                <i className="mn-pill mn-pill-blue">{count} {plural(count)}</i>
                {c.key === "serikali" && (
                  <span className="mn-inst-row">
                    {INSTITUTIONS.map((i) => (
                      <span key={i.name} className={`mn-inst ${i.cls}`} title={i.name}>
                        {i.name.slice(0, 2).toUpperCase()}
                      </span>
                    ))}
                  </span>
                )}
              </span>
              <span className="mn-cat-amount">{fmt(t?.balance ?? 0)}</span>
              <span className="mn-cat-arrow">›</span>
            </button>
          );
        })}
      </section>

      <div className="mn-warn-banner">
        <span className="mn-warn-i">i</span>
        <div>
          <strong>Ujumbe Muhimu</strong>
          <small>Lipa madeni yako kwa wakati ili kuepuka adhabu na kufungiwa huduma.</small>
        </div>
        <span className="mn-warn-shield">🛡️</span>
      </div>

      <button
        className="mn-pay-main"
        disabled={unpaid.length === 0}
        onClick={() => setPaying(unpaid[0])}
      >
        💳 {unpaid.length === 0 ? "Hakuna deni la kulipa" : "Lipa Sasa →"}
      </button>

      <div className="mn-section-head">
        <h2>Madeni Yanayosubiri</h2>
      </div>

      {unpaid.length === 0 && <p className="mn-empty">Hakuna deni linalosubiri kulipwa.</p>}
      {unpaid.map((d) => {
        const cat = CATEGORIES.find((c) => c.key === d.category);
        return (
          <article key={d.id} className="mn-debt">
            <span className={`mn-debt-tile ${cat?.tile ?? "mn-tile-purple"}`}>{cat?.icon ?? "💬"}</span>
            <div className="mn-debt-body">
              <strong>{d.creditor}</strong>
              <small>
                {d.description && `${d.description} • `}
                {d.vehicle_plate && `${d.vehicle_plate} • `}
                Tarehe {fmtDate(d.date_incurred)}
              </small>
            </div>
            <div className="mn-debt-right">
              <b>{fmt(d.balance)}</b>
              <button className="mn-pay-small" onClick={() => setPaying(d)}>Lipa</button>
            </div>
          </article>
        );
      })}

      <button className="mn-add-main" onClick={() => setAdding(true)}>+ Ongeza Deni Jipya</button>

      {modals}
    </div>
  );
}

function errorText(e: unknown): string {
  return (e as Error).message || "Kitu kimeenda vibaya. Jaribu tena.";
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
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`Lipa: ${debt.creditor}`} onClose={onClose}>
      <p className="mn-modal-hint">Deni lililobaki: {fmt(debt.balance)}</p>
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
      {err && <div className="mn-madeni-error">{err}</div>}
      <button className="mn-submit" disabled={busy} onClick={submit}>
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
  onSubmit: (body: Record<string, string | number | null>) => Promise<void>;
}) {
  const [category, setCategory] = useState("fundi");
  const [institution, setInstitution] = useState("TRA");
  const [creditor, setCreditor] = useState("");
  const [vehiclePlate, setVehiclePlate] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [dateIncurred, setDateIncurred] = useState(today());
  const [dueDate, setDueDate] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const isGov = category === "serikali";
  const finalCreditor = isGov ? institution : creditor.trim();

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      await onSubmit({
        creditor: finalCreditor,
        category,
        vehicle_plate: vehiclePlate.trim(),
        description: description.trim(),
        amount: Number(amount),
        date_incurred: dateIncurred,
        due_date: dueDate || null,
      });
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Ongeza Deni Jipya" onClose={onClose}>
      <label>
        Aina
        <select value={category} onChange={(e) => setCategory(e.target.value)}>
          {CATEGORIES.map((c) => (
            <option key={c.key} value={c.key}>{c.label}</option>
          ))}
        </select>
      </label>
      {isGov ? (
        <label>
          Taasisi
          <select value={institution} onChange={(e) => setInstitution(e.target.value)}>
            {INSTITUTIONS.map((i) => (
              <option key={i.name} value={i.name}>{i.name}</option>
            ))}
          </select>
        </label>
      ) : (
        <label>
          Mdai (fundi/muuzaji)
          <input value={creditor} onChange={(e) => setCreditor(e.target.value)} />
        </label>
      )}
      <label>
        Gari (si lazima)
        <input value={vehiclePlate} onChange={(e) => setVehiclePlate(e.target.value)} />
      </label>
      <label>
        Maelezo
        <input value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      <label>
        Kiasi (TSh)
        <input type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} />
      </label>
      <label>
        Tarehe ya deni
        <input type="date" value={dateIncurred} onChange={(e) => setDateIncurred(e.target.value)} />
      </label>
      <label>
        Tarehe ya mwisho ya kulipa (si lazima)
        <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
      </label>
      {err && <div className="mn-madeni-error">{err}</div>}
      <button className="mn-submit" disabled={busy || !finalCreditor || !amount} onClick={submit}>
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
    <div className="mn-modal-backdrop" onClick={onClose}>
      <div className="mn-modal" onClick={(e) => e.stopPropagation()}>
        <div className="mn-modal-head">
          <h3>{title}</h3>
          <button className="mn-close" onClick={onClose} aria-label="Funga">×</button>
        </div>
        <div className="mn-modal-body">{children}</div>
      </div>
    </div>
  );
}
