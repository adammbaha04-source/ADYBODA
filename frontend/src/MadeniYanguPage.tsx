import React, { useCallback, useEffect, useMemo, useState } from "react";
import { request } from "./api";
import CategoryDetail from "./CategoryDetail";
import "./MadeniYanguPage.css";

type DebtStatus = "unpaid" | "partial" | "paid";

interface Payment {
  id: number;
  amount: number;
  paid_on: string;
  note: string;
  source: "collection" | "owner_pocket" | "other" | "unspecified";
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
  vehicle: number | null;
  gov_type: string;
  daily_rate: number | null;
}

interface Summary {
  total: number;
  paid: number;
  balance: number;
  pending_count: number;
  overdue_count: number;
  by_category: Record<string, { total: number; balance: number; count: number }>;
}

interface VehicleOpt {
  id: number;
  name: string;
}

type Body = Record<string, string | number | boolean | null>;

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

// Aina za malipo ya serikali kwenye fomu ya kuongeza deni. `type` ni aina ya deni kwenye server.
const GOV_KINDS = [
  { name: "TRA", type: "tra" },
  { name: "Bima", type: "bima" },
  { name: "LATRA", type: "" },
  { name: "Maegesho", type: "maegesho" },
  { name: "Wrong Parking", type: "wrong_parking" },
  { name: "Police Fine", type: "police" },
];

const GOV_HINTS: Record<string, string> = {
  tra: "Makadirio ya mwaka yatagawanywa robo 4 sawa (Q1 hadi Q4). Robo ikiisha bila kulipwa, deni lake litaonekana hapa. Ukilipa kupitia Payment (TRA), robo ya zamani zaidi inafungwa.",
  maegesho:
    "Ushuru wa kawaida ni TSh 500 kwa siku. Si kila siku unatozwa, kwa hiyo andika deni halisi ulilolikuta ili mfumo uanze sawa. Unaweza kulisahihisha wakati wowote.",
  bima: "Deni la bima hutengenezwa lenyewe ukiweka Insurance kwenye gari. Tumia hapa kama bima imeshaisha tayari.",
  wrong_parking: "Kwa kawaida faini hii hulipwa lote kwa mara moja.",
  police: "Faini ya police kawaida hulipwa papo hapo. Weka deni hapa ikitokea tu.",
};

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
  const [vehicles, setVehicles] = useState<VehicleOpt[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [paying, setPaying] = useState<Debt | null>(null);
  const [adjusting, setAdjusting] = useState<Debt | null>(null);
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

  // Magari ya kuchagua kwenye fomu ya madeni ya serikali.
  useEffect(() => {
    request<VehicleOpt[] | { results: VehicleOpt[] }>("/vehicles/")
      .then((v) => setVehicles(Array.isArray(v) ? v : v.results))
      .catch(() => setVehicles([]));
  }, []);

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

  // Majina ya safu kwa kila aina: [kifaa/maelezo, muuzaji/mdai]
  const HEAD: Record<string, [string, string]> = {
    service: ["Kifaa", "Muuzaji"],
    serikali: ["Maelezo", "Taasisi"],
    fundi: ["Kazi", "Fundi"],
    mengineyo: ["Maelezo", "Mdai"],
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

      {adjusting && (
        <AdjustModal
          debt={adjusting}
          onClose={() => setAdjusting(null)}
          onSubmit={async (currentDebt) => {
            await request(`/personal-debts/${adjusting.id}/adjust/`, {
              method: "POST",
              body: JSON.stringify({ current_debt: currentDebt }),
            });
            setAdjusting(null);
            load();
          }}
        />
      )}

      {adding && (
        <AddModal
          vehicles={vehicles}
          onClose={() => setAdding(false)}
          onSubmit={async (path, body) => {
            await request(path, { method: "POST", body: JSON.stringify(body) });
            setAdding(false);
            load();
          }}
        />
      )}
    </>
  );

  // Ukurasa wa record ya aina moja: muundo mmoja kwa aina zote nne.
  if (active) {
    const meta = CATEGORIES.find((c) => c.key === active);
    return (
      <>
        <CategoryDetail
          title={meta?.label ?? ""}
          sub={meta?.sub ?? ""}
          secondColumn={HEAD[active][0]}
          debts={inCategory}
          onBack={() => setActive(null)}
          onPay={(d) => setPaying(d)}
          onAdjust={(d) => setAdjusting(d)}
        />
        {modals}
      </>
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
              {d.daily_rate ? (
                <button className="mn-pay-small" onClick={() => setAdjusting(d)}>Sahihisha</button>
              ) : null}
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
  onSubmit: (body: { amount: number; paid_on: string; note: string; source: "collection" | "owner_pocket" | "other" }) => Promise<void>;
}) {
  const [amount, setAmount] = useState(String(debt.balance));
  const [paidOn, setPaidOn] = useState(today());
  const [note, setNote] = useState("");
  const [source, setSource] = useState<"collection" | "owner_pocket" | "other">("collection");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      await onSubmit({ amount: Number(amount), paid_on: paidOn, note, source });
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
        Chanzo cha fedha
        <select value={source} onChange={(e) => setSource(e.target.value as typeof source)}>
          <option value="collection">Makusanyo ya biashara</option>
          <option value="owner_pocket">Mfukoni mwa mmiliki</option>
          <option value="other">Chanzo kingine</option>
        </select>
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

// Kusahihisha deni linalokua kila siku (Maegesho) kwa kiasi halisi ulichokiona.
function AdjustModal({
  debt,
  onClose,
  onSubmit,
}: {
  debt: Debt;
  onClose: () => void;
  onSubmit: (currentDebt: number) => Promise<void>;
}) {
  const [value, setValue] = useState(String(debt.balance));
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      await onSubmit(Number(value));
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`Sahihisha: ${debt.creditor}`} onClose={onClose}>
      <p className="mn-modal-hint">Mfumo unaonyesha: {fmt(debt.balance)}</p>
      <label>
        Deni halisi ulilolikuta (TSh)
        <input type="number" min={0} value={value} onChange={(e) => setValue(e.target.value)} />
      </label>
      <p className="mn-modal-hint">
        Kuanzia hapo, mfumo utaendelea kuongeza TSh {debt.daily_rate?.toLocaleString("en-US")} kwa kila siku.
      </p>
      {err && <div className="mn-madeni-error">{err}</div>}
      <button className="mn-submit" disabled={busy || value === ""} onClick={submit}>
        {busy ? "Inahifadhi..." : "Hifadhi Marekebisho"}
      </button>
    </Modal>
  );
}

function AddModal({
  vehicles,
  onClose,
  onSubmit,
}: {
  vehicles: VehicleOpt[];
  onClose: () => void;
  onSubmit: (path: string, body: Body) => Promise<void>;
}) {
  const [category, setCategory] = useState("fundi");
  const [kindName, setKindName] = useState("TRA");
  const [creditor, setCreditor] = useState("");
  const [vehicleId, setVehicleId] = useState(vehicles.length === 1 ? String(vehicles[0].id) : "");
  const [vehiclePlate, setVehiclePlate] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [dateIncurred, setDateIncurred] = useState(today());
  const [dueDate, setDueDate] = useState("");
  // TRA
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [annual, setAnnual] = useState("");
  // Maegesho
  const [startDate, setStartDate] = useState(today());
  const [rate, setRate] = useState("500");
  const [currentDebt, setCurrentDebt] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const isGov = category === "serikali";
  const kind = GOV_KINDS.find((k) => k.name === kindName) ?? GOV_KINDS[0];
  const govType = isGov ? kind.type : "";
  const isTra = govType === "tra";
  const isMaegesho = govType === "maegesho";
  // Madeni ya serikali yanayounganishwa na fomu ya Payment yanahitaji gari.
  const needsVehicle = isGov && kind.type !== "";

  const canSubmit = (() => {
    if (needsVehicle && !vehicleId) return false;
    if (isTra) return !!annual && !!year;
    if (isMaegesho) return !!startDate;
    if (isGov) return !!amount;
    return !!creditor.trim() && !!amount;
  })();

  const submit = async () => {
    setErr("");
    setBusy(true);
    try {
      if (isTra) {
        await onSubmit("/personal-debts/tra-plan/", {
          vehicle: Number(vehicleId),
          year: Number(year),
          annual_amount: Number(annual),
        });
      } else if (isMaegesho) {
        await onSubmit("/personal-debts/maegesho-start/", {
          vehicle: Number(vehicleId),
          start_date: startDate,
          daily_rate: Number(rate) || 500,
          current_debt: currentDebt === "" ? null : Number(currentDebt),
        });
      } else {
        await onSubmit("/personal-debts/", {
          creditor: isGov ? kind.name : creditor.trim(),
          category,
          vehicle: vehicleId ? Number(vehicleId) : null,
          vehicle_plate: vehicleId ? "" : vehiclePlate.trim(),
          gov_type: govType,
          allow_partial: !isGov || kind.name === "Maegesho",
          description: description.trim(),
          amount: Number(amount),
          date_incurred: dateIncurred,
          due_date: dueDate || null,
        });
      }
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const vehicleField =
    vehicles.length > 0 ? (
      <label>
        Gari {needsVehicle ? "" : "(si lazima)"}
        <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)}>
          <option value="">Chagua gari</option>
          {vehicles.map((v) => (
            <option key={v.id} value={v.id}>{v.name}</option>
          ))}
        </select>
      </label>
    ) : (
      <label>
        Gari (si lazima)
        <input value={vehiclePlate} onChange={(e) => setVehiclePlate(e.target.value)} />
      </label>
    );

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
          <select value={kindName} onChange={(e) => setKindName(e.target.value)}>
            {GOV_KINDS.map((k) => (
              <option key={k.name} value={k.name}>{k.name}</option>
            ))}
          </select>
        </label>
      ) : (
        <label>
          Mdai (fundi/muuzaji)
          <input value={creditor} onChange={(e) => setCreditor(e.target.value)} />
        </label>
      )}

      {isGov && GOV_HINTS[kind.type] && <p className="mn-modal-hint">{GOV_HINTS[kind.type]}</p>}

      {vehicleField}

      {isTra && (
        <>
          <label>
            Mwaka
            <input type="number" min={2000} max={2100} value={year} onChange={(e) => setYear(e.target.value)} />
          </label>
          <label>
            Makadirio ya mwaka mzima (TSh)
            <input type="number" min={4} value={annual} onChange={(e) => setAnnual(e.target.value)} />
          </label>
          {Number(annual) >= 4 && (
            <p className="mn-modal-hint">
              Kila robo: {fmt(Math.floor(Number(annual) / 4))}. Robo huisha Machi 31, Juni 30, Septemba 30 na Desemba 31.
            </p>
          )}
        </>
      )}

      {isMaegesho && (
        <>
          <label>
            Anza kuhesabu tarehe
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </label>
          <label>
            Ushuru kwa siku (TSh)
            <input type="number" min={1} value={rate} onChange={(e) => setRate(e.target.value)} />
          </label>
          <label>
            Deni halisi ulilolikuta (si lazima)
            <input
              type="number"
              min={0}
              value={currentDebt}
              onChange={(e) => setCurrentDebt(e.target.value)}
              placeholder="Mfano 7000"
            />
          </label>
        </>
      )}

      {!isTra && !isMaegesho && (
        <>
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
        </>
      )}

      {err && <div className="mn-madeni-error">{err}</div>}
      <button className="mn-submit" disabled={busy || !canSubmit} onClick={submit}>
        {busy ? "Inahifadhi..." : isTra ? "Weka Makadirio" : isMaegesho ? "Anza Kuhesabu" : "Hifadhi Deni"}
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
