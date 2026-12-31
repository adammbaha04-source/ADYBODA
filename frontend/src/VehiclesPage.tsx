import { useEffect, useState, type FormEvent } from "react";
import { changeDriver, createVehicle, getDebtSummaries, updateVehicle, type DebtBundle } from "./api";
import { listAllLostDays } from "./api_extra";
import DriverSection from "./DriverSection";
import FleetCard, { FleetCardSkeleton } from "./FleetCard";
import { shortDate, todayYMD, tsh } from "./format";
import type { DebtEntry, DebtSummary, LostDays, Vehicle } from "./types";
import AppDialog from "./AppDialog";
import "./vehicles-dashboard.css";

// Vehicle types. The owner types the amount per day and the working days per week.
export const PRESETS = [
  { key: "Bajaj", label: "Bajaj", days: 6, daily: 16000, hint: "Hufanya kazi Jumatatu–Jumamosi (siku 6)" },
  { key: "Bodaboda", label: "Bodaboda", days: 7, daily: 10000, hint: "Hufanya kazi siku zote 7 za wiki" },
  { key: "Daladala", label: "Daladala", days: 6, daily: 0, hint: "Weka kiwango chako cha siku; siku za kazi unaweza kubadilisha" },
];

export interface PeriodSel { mode: "month" | "week"; week: number; }

const WEEK_RE = /Week (\d+): Income (\d+) vs Target (\d+)/;
const WEEK_TYPES = ["WEEKLY_DEFICIT", "WEEKLY_EXCESS", "EXCESS_PAYMENT", "NO_CHANGE"];

// Kumbukumbu ya mwisho (memory) ili kadi zionekane papo hapo ukirudi kwenye ukurasa huu.
const cache: { debt: Record<string, DebtBundle[]>; lost: LostDays[] | null } = { debt: {}, lost: null };

function weekRowOf(entries: DebtEntry[], week: number) {
  for (const e of entries) {
    if (!WEEK_TYPES.includes(e.type)) continue;
    const m = e.notes.match(WEEK_RE);
    if (m && Number(m[1]) === week) return { start: e.date, income: Number(m[2]), target: Number(m[3]), remaining: e.remaining_debt };
  }
  return null;
}

// ---------- Add vehicle ----------
export function AddVehicleForm({ onSaved, onCancel }: { onSaved: () => void; onCancel: () => void }) {
  const [name, setName] = useState("");
  const [type, setType] = useState("Bajaj");
  const [colour, setColour] = useState("");
  const [engineNumber, setEngineNumber] = useState("");
  const [marketValue, setMarketValue] = useState("");
  const [fleetEntryDate, setFleetEntryDate] = useState(todayYMD());
  const [purchaseDate, setPurchaseDate] = useState(todayYMD());
  const [purchasePrice, setPurchasePrice] = useState("");
  const [capitalSource, setCapitalSource] = useState<"" | "profit" | "loan" | "personal" | "external">("");
  const [profitInvestedAmount, setProfitInvestedAmount] = useState("");
  const [residualValue, setResidualValue] = useState("0");
  const [usefulLife, setUsefulLife] = useState("60");
  const preset = PRESETS.find((p) => p.key === type) ?? PRESETS[0];
  const [amount, setAmount] = useState(String(preset.daily));
  const [days, setDays] = useState(String(preset.days));
  const [driverName, setDriverName] = useState("");
  const [driverPhone, setDriverPhone] = useState("");
  const [startDate, setStartDate] = useState(todayYMD());
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function pickType(key: string) {
    const p = PRESETS.find((x) => x.key === key) ?? PRESETS[0];
    setType(key); setAmount(String(p.daily)); setDays(String(p.days));
  }

  const weekly = (Number(amount) || 0) * (Number(days) || 0);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const d = Number(days);
    if (!d || d < 1 || d > 7) { setError("Siku za kazi kwa wiki ziwe kati ya 1 na 7."); return; }
    setBusy(true); setError("");
    try {
      if (!purchaseDate || Number(purchasePrice) <= 0 || !capitalSource || Number(residualValue) < 0 || Number(residualValue) > Number(purchasePrice) || Number(usefulLife) <= 0 || (capitalSource === "profit" && (Number(profitInvestedAmount) < 0 || Number(profitInvestedAmount) > Number(purchasePrice)))) {
        setError("Kagua tarehe ya ununuzi, bei, residual value na muda wa matumizi.");
        setBusy(false); return;
      }
      const v = await createVehicle(name.trim().toUpperCase(), Number(amount), d, type, {
        colour: colour.trim(), engine_number: engineNumber.trim(),
        market_value: marketValue.trim() ? Number(marketValue) : null,
        fleet_entry_date: fleetEntryDate, fleet_exit_date: null,
        acquisition_date: purchaseDate, acquisition_cost: Number(purchasePrice),
        residual_value: Number(residualValue), useful_life_months: Number(usefulLife),
        depreciation_method: "straight_line",
      }, capitalSource, capitalSource === "profit" ? Number(profitInvestedAmount || purchasePrice) : 0);
      if (driverName.trim()) await changeDriver(v.id, driverName.trim(), driverPhone.trim(), startDate);
      onSaved();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <form className="card add-form" onSubmit={submit}>
      <h3>Ongeza Gari</h3>
      <label>Namba ya gari *<input value={name} onChange={(e) => setName(e.target.value)} placeholder="mfano: MC 123 ABC" required /></label>
      <div className="type-pick">
        {PRESETS.map((p) => (
          <label key={p.key} className={type === p.key ? "on" : ""}>
            <input type="radio" name="vtype" checked={type === p.key} onChange={() => pickType(p.key)} />
            <span>{p.label}</span>
            <small>{p.hint}</small>
          </label>
        ))}
      </div>
      <label>Kiasi kwa siku (TSh) *<input type="number" inputMode="numeric" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} required /></label>
      <label>Siku za kufanya kazi kwa wiki *<input type="number" inputMode="numeric" min={1} max={7} value={days} onChange={(e) => setDays(e.target.value)} required /></label>
      <label>Rangi ya chombo<input value={colour} onChange={(e) => setColour(e.target.value)} placeholder="Mfano: Njano" /></label>
      <label>Namba ya Engine<input value={engineNumber} onChange={(e) => setEngineNumber(e.target.value)} placeholder="Namba iliyo kwenye engine" /></label>
      <label>Tarehe gari limeingia kwenye biashara *<input type="date" value={fleetEntryDate} onChange={(e) => setFleetEntryDate(e.target.value)} required /></label>
      <label>Tarehe ya kununua chombo *<input type="date" value={purchaseDate} onChange={(e) => setPurchaseDate(e.target.value)} required /></label>
      <label>Bei ya kununulia (TSh) *<input type="number" inputMode="numeric" min={1} value={purchasePrice} onChange={(e) => { setPurchasePrice(e.target.value); if (capitalSource === "profit") setProfitInvestedAmount(e.target.value); }} required /></label>
      <label>Chanzo cha fedha za kununua chombo *
        <select value={capitalSource} onChange={(e) => { const source = e.target.value as "profit" | "loan" | "personal" | "external"; setCapitalSource(source); setProfitInvestedAmount(source === "profit" ? purchasePrice : "0"); }} required>
          <option value="">Chagua chanzo cha fedha</option>
          <option value="profit">Faida ya biashara</option>
          <option value="loan">Mkopo</option>
          <option value="personal">Akiba binafsi</option>
          <option value="external">Fedha za nje ya biashara</option>
        </select>
      </label>
      {capitalSource === "profit" && <label>Kiasi kilichotoka kwenye faida (TSh)
        <input type="number" inputMode="numeric" min={0} max={Number(purchasePrice) || undefined} value={profitInvestedAmount} onChange={(e) => setProfitInvestedAmount(e.target.value)} placeholder={purchasePrice || "Kiasi cha faida"} required />
        <small>Kwa chaguo-msingi ni bei yote ya ununuzi; unaweza kubadilisha.</small>
      </label>}
      <label>Thamani ya sasa sokoni (TSh)<input type="number" inputMode="numeric" min={0} value={marketValue} onChange={(e) => setMarketValue(e.target.value)} placeholder="Hiari; makadirio ya sasa" /></label>
      <label>Thamani ya mwisho baada ya uchakavu (TSh)<input type="number" inputMode="numeric" min={0} value={residualValue} onChange={(e) => setResidualValue(e.target.value)} required /></label>
      <label>Muda wa matumizi (miezi) *<input type="number" min={1} value={usefulLife} onChange={(e) => setUsefulLife(e.target.value)} required /></label>
      <p className="week-preview">Target ya wiki: {tsh(weekly)}</p>
      <label>Jina la dereva (si lazima)<input value={driverName} onChange={(e) => setDriverName(e.target.value)} placeholder="Jina kamili" /></label>
      <label>Simu ya dereva (si lazima)<input value={driverPhone} onChange={(e) => setDriverPhone(e.target.value)} inputMode="tel" placeholder="0712345678" /></label>
      <label>Tarehe dereva alipoanza<input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} /></label>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button type="submit" disabled={busy}>{busy ? "Inahifadhi..." : "Hifadhi Gari"}</button>
        <button type="button" className="ghost" onClick={onCancel}>Sitisha</button>
      </div>
    </form>
  );
}

// ---------- Edit vehicle (inline, opened by Edit button) ----------
// Vehicle fields on top, then the driver section (Hariri dereva / Badili dereva).
function EditVehicleInline({
  vehicle, onSaved, onClose, onRefresh,
}: { vehicle: Vehicle; onSaved: () => void; onClose: () => void; onRefresh: () => void }) {
  const [name, setName] = useState(vehicle.name);
  const [type, setType] = useState(vehicle.vehicle_type);
  const [colour, setColour] = useState(vehicle.colour ?? "");
  const [engineNumber, setEngineNumber] = useState(vehicle.engine_number ?? "");
  const [marketValue, setMarketValue] = useState(vehicle.market_value == null ? "" : String(vehicle.market_value));
  const [fleetEntryDate, setFleetEntryDate] = useState(vehicle.fleet_entry_date ?? "");
  const [fleetExitDate, setFleetExitDate] = useState(vehicle.fleet_exit_date ?? "");
  const [amount, setAmount] = useState(String(vehicle.daily_target));
  const [days, setDays] = useState(String(vehicle.working_days_count));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await updateVehicle(vehicle.id, {
        name: name.trim().toUpperCase(), vehicle_type: type,
        colour: colour.trim(), engine_number: engineNumber.trim(),
        market_value: marketValue.trim() ? Number(marketValue) : null,
        fleet_entry_date: fleetEntryDate || null, fleet_exit_date: fleetExitDate || null,
        daily_target: Number(amount), working_days_count: Number(days),
      });
      onSaved();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <div className="vehicle-edit" onClick={(e) => e.stopPropagation()}>
      <form className="inline-edit" onSubmit={save}>
        <label>Namba ya gari<input value={name} onChange={(e) => setName(e.target.value)} required /></label>
        <label>Rangi ya chombo<input value={colour} onChange={(e) => setColour(e.target.value)} placeholder="Mfano: Njano" /></label>
        <label>Namba ya Engine<input value={engineNumber} onChange={(e) => setEngineNumber(e.target.value)} /></label>
        <label>Thamani ya sasa sokoni (TSh)<input type="number" min={0} value={marketValue} onChange={(e) => setMarketValue(e.target.value)} /></label>
        <label>Tarehe gari limeingia kwenye biashara *<input type="date" value={fleetEntryDate} onChange={(e) => setFleetEntryDate(e.target.value)} required /></label>
        <label>Tarehe ya kuuza/kutoa gari (si lazima)<input type="date" value={fleetExitDate} onChange={(e) => setFleetExitDate(e.target.value)} /></label>
        <div className="type-pick">
          {PRESETS.map((p) => (
            <label key={p.key} className={type === p.key ? "on" : ""}>
              <input type="radio" name={"edit-" + vehicle.id} checked={type === p.key} onChange={() => setType(p.key)} />
              <span>{p.label}</span>
            </label>
          ))}
        </div>
        <label>Kiasi kwa siku (TSh)<input type="number" inputMode="numeric" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} required /></label>
        <label>Siku za kazi kwa wiki<input type="number" inputMode="numeric" min={1} max={7} value={days} onChange={(e) => setDays(e.target.value)} required /></label>
        <p className="week-preview">Target ya wiki: {tsh((Number(amount) || 0) * (Number(days) || 0))}</p>
        {error && <p className="error">{error}</p>}
        <div className="row">
          <button type="submit" disabled={busy}>{busy ? "Inahifadhi..." : "Hifadhi"}</button>
          <button type="button" className="ghost" onClick={onClose}>Funga</button>
        </div>
      </form>

      <DriverSection vehicle={vehicle} onSaved={onRefresh} />
    </div>
  );
}

// ---------- Vehicle card ----------
// Taarifa (deni + siku za hasara) zinaletwa na orodha kwa ombi moja, kisha kila kadi inazitumia.
export function VehicleCard(props: {
  vehicle: Vehicle; month: string; period: PeriodSel;
  bundle?: DebtBundle; lost: LostDays[];
  onOpen: () => void; onDelete: () => void; onUpdated: () => void; canManage: boolean;
  index?: number;
}) {
  const { vehicle, month, period, bundle, lost, onOpen, onDelete, onUpdated, canManage } = props;
  const [editing, setEditing] = useState(false);

  const s: DebtSummary | null = bundle?.summary ?? null;
  const entries: DebtEntry[] = bundle?.entries ?? [];
  const lostDays = lost
    .filter((r) => r.vehicle === vehicle.id && r.month === month && (period.mode === "month" || r.week_number === period.week))
    .reduce((sum, r) => sum + (Number(r.days) || 0), 0);

  const latest = [...vehicle.driver_periods].sort((a, b) => a.from_date.localeCompare(b.from_date)).pop();
  const monthTarget = s ? s.weekly_target * (vehicle.include_week5 ? 5 : 4) : 0;
  const week = period.mode === "week" ? weekRowOf(entries, period.week) : null;
  const dashboardTarget = period.mode === "week"
    ? (week?.target ?? vehicle.daily_target * vehicle.working_days_count)
    : monthTarget;

  // Mapato ya mwezi = jumla ya mapato ya kila wiki ya mwezi huu (si deni lililolipwa).
  const monthIncome = entries.reduce((sum, e) => {
    if (!WEEK_TYPES.includes(e.type) || e.month !== month) return sum;
    const m = e.notes.match(WEEK_RE);
    return m ? sum + Number(m[2]) : sum;
  }, 0);
  const dashboardPaid = period.mode === "week" ? (week?.income ?? 0) : monthIncome;

  const dashboardDebt = s?.ending_debt ?? 0;
  const totalDays = vehicle.working_days_count * (period.mode === "week" ? 1 : (vehicle.include_week5 ? 5 : 4));

  return (
    <>
      {!s && <FleetCardSkeleton index={props.index ?? 0} />}

      {s && (
        <FleetCard
          vehicle={vehicle}
          index={props.index ?? 0}
          driverName={latest?.driver_name ?? ""}
          driverPhone={latest?.phone ?? ""}
          target={dashboardTarget}
          paid={dashboardPaid}
          debt={dashboardDebt}
          lostDays={lostDays}
          totalDays={totalDays}
          canManage={canManage}
          onOpen={onOpen}
          onRecord={onOpen}
          onEdit={() => setEditing((v) => !v)}
          onDelete={onDelete}
        />
      )}

      {canManage && editing && (
        <AppDialog title={`Hariri gari · ${vehicle.name}`} onClose={() => setEditing(false)} size="large">
          <EditVehicleInline vehicle={vehicle} onSaved={() => { setEditing(false); onUpdated(); }} onClose={() => setEditing(false)} onRefresh={onUpdated} />
        </AppDialog>
      )}

      {s && period.mode === "week" && (
        <div className="week-block">
          <div className="wb-title">WEEK {period.week}</div>
          {week ? (
            <>
              <div className="wb-range">{shortDate(week.start)} – {shortDate(addDaysLocal(week.start, vehicle.working_days_count - 1))}</div>
              <div className="row-line"><span>Target ya wiki:</span><b className="blue">{tsh(week.target)}</b></div>
              <div className="row-line"><span>Imekusanywa:</span><b className="green">{tsh(week.income)}</b></div>
              <div className="row-line"><span>Imebaki:</span><b className="red">{tsh(week.remaining)}</b></div>
            </>
          ) : <p className="driver">Hakuna data ya Week {period.week} mwezi huu</p>}
        </div>
      )}
    </>
  );
}

function addDaysLocal(ymd: string, n: number): string {
  const [y, m, d] = ymd.split("-").map(Number);
  const dt = new Date(y, m - 1, d + n);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
}

// ---------- List ----------
export default function VehiclesPage(props: {
  vehicles: Vehicle[]; canManage: boolean; month: string; tick: number; period: PeriodSel;
  onMonthChange?: (month: string) => void;
  onPeriodModeChange?: (mode: "month" | "week") => void;
  onWeekChange?: (week: number) => void;
  onOpen: (v: Vehicle) => void; onDelete: (v: Vehicle) => void; onAdded: () => void; onUpdated: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const [bundles, setBundles] = useState<DebtBundle[] | null>(cache.debt[props.month] ?? null);
  const [lost, setLost] = useState<LostDays[]>(cache.lost ?? []);

  // Ombi MOJA kwa magari yote (si ombi kwa kila gari). Kumbukumbu ya zamani inaonekana papo hapo.
  useEffect(() => {
    let alive = true;
    setBundles(cache.debt[props.month] ?? null);
    getDebtSummaries(props.month)
      .then((d) => { cache.debt[props.month] = d; if (alive) setBundles(d); })
      .catch(() => { /* tunaendelea kuonyesha tulichonacho */ });
    listAllLostDays()
      .then((r) => { cache.lost = r; if (alive) setLost(r); })
      .catch(() => { /* ignore */ });
    return () => { alive = false; };
  }, [props.month, props.tick, props.vehicles.length]);

  // Muhtasari wa fleet nzima kwa kipindi kilichochaguliwa.
  const totals = props.vehicles.reduce((acc, vehicle) => {
    const bundle = bundles?.find((b) => b.vehicle_id === vehicle.id);
    const summary = bundle?.summary;
    const entries = bundle?.entries ?? [];
    const weekly = (periodWeek: number) => weekRowOf(entries, periodWeek);
    let target = 0;
    let given = 0;
    if (props.period.mode === "week") {
      const week = weekly(props.period.week);
      target = week?.target ?? vehicle.daily_target * vehicle.working_days_count;
      given = week?.income ?? 0;
    } else {
      target = summary ? summary.weekly_target * (vehicle.include_week5 ? 5 : 4) : 0;
      given = entries.reduce((sum, entry) => {
        if (!WEEK_TYPES.includes(entry.type) || entry.month !== props.month) return sum;
        const match = entry.notes.match(WEEK_RE);
        return match ? sum + Number(match[2]) : sum;
      }, 0);
    }
    acc.target += target;
    acc.given += given;
    return acc;
  }, { target: 0, given: 0 });
  const totalRemain = Math.max(totals.target - totals.given, 0);
  const collectionPct = totals.target > 0 ? (totals.given / totals.target) * 100 : 0;
  const remainPct = totals.target > 0 ? (totalRemain / totals.target) * 100 : 0;
  const progressPct = Math.min(Math.max(collectionPct, 0), 100);

  return (
    <>
      <section className="vehicle-period-summary" aria-label="Muhtasari wa magari kwa kipindi">
        <div className="vps-topline"><div className="vps-heading">
          <span className="vps-heading-mark" aria-hidden="true">360°</span>
          <div><strong>Muhtasari wa Makusanyo</strong><small>{props.period.mode === "week" ? `Wiki ${props.period.week}` : "Mwezi"} · {props.month}</small></div>
        </div><span className="vps-count">{props.vehicles.length} {props.vehicles.length === 1 ? "gari" : "magari"}</span></div>
        <div className="vps-grid">
          <article className="vps-item target"><div className="vps-label"><span className="vps-dot" /> <small>Total Target</small></div><strong>{tsh(totals.target)}</strong><span className="vps-foot">Lengo la kipindi</span></article>
          <article className="vps-item given"><div className="vps-label"><span className="vps-dot" /> <small>Total Given</small></div><strong>{tsh(totals.given)}</strong><span className="vps-foot">{collectionPct.toFixed(1)}% makusanyo</span></article>
          <article className="vps-item remain"><div className="vps-label"><span className="vps-dot" /> <small>Remain</small></div><strong>{tsh(totalRemain)}</strong><span className="vps-foot">{remainPct.toFixed(1)}% imebaki</span></article>
        </div>
        <div className="vps-progress-wrap">
          <div className="vps-progress-heading"><span>Maendeleo ya makusanyo</span><strong>{collectionPct.toFixed(1)}%</strong></div>
          <div className="vps-progress-track" role="progressbar" aria-label="Asilimia ya makusanyo" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progressPct}>
            <span style={{ width: `${progressPct}%` }} />
          </div>
          <div className="vps-progress-legend"><span><i className="collected" /> Imekusanywa</span><span><i className="outstanding" /> Imebaki</span></div>
        </div>
      </section>
      {props.canManage && !adding && <button className="btn-add" onClick={() => setAdding(true)}>+ Ongeza Gari</button>}
      {props.canManage && adding && (
        <AppDialog title="Ongeza Gari" onClose={() => setAdding(false)} size="large">
          <AddVehicleForm onSaved={() => { setAdding(false); props.onAdded(); }} onCancel={() => setAdding(false)} />
        </AppDialog>
      )}
      {props.vehicles.length === 0 && !adding && <p className="card">Hakuna gari bado. Bonyeza + Ongeza Gari.</p>}
      {props.vehicles.map((v, i) => (
        <VehicleCard
          key={v.id}
          index={i}
          vehicle={v}
          month={props.month}
          period={props.period}
          bundle={bundles?.find((b) => b.vehicle_id === v.id)}
          lost={lost}
          onOpen={() => props.onOpen(v)}
          onDelete={() => props.onDelete(v)}
          onUpdated={props.onUpdated}
          canManage={props.canManage}
        />
      ))}
    </>
  );
}
