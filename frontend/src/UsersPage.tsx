import { useEffect, useState, type FormEvent } from "react";
import { createTeamMember, deleteTeamMember, listTeam, listFormerDrivers } from "./api";
import { updateTeamMember } from "./api_extra";
import type { TeamMember, Vehicle, FormerDriverArchive } from "./types";
import "./UsersPage.css";
import AppDialog from "./AppDialog";

type TeamRole = "manager" | "driver";

// Fomu ya kuhariri mtumiaji mmoja (inafunguka chini ya jina lake).
function TeamEditor({
  member, vehicles, onSaved, onCancel,
}: { member: TeamMember; vehicles: Vehicle[]; onSaved: () => void; onCancel: () => void }) {
  const [username, setUsername] = useState(member.username);
  const [phone, setPhone] = useState(member.phone || "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<TeamRole>(member.role as TeamRole);
  const [picked, setPicked] = useState<number[]>(member.vehicles.map((v) => v.id));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function toggle(id: number) {
    setPicked((cur) => {
      if (role === "driver") return cur.includes(id) ? [] : [id];
      return cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
    });
  }

  function changeRole(r: TeamRole) {
    setRole(r);
    if (r === "driver") setPicked((cur) => cur.slice(0, 1));
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (password && password.length < 6) { setError("Nenosiri jipya lazima liwe na herufi 6 au zaidi."); return; }
    if (role === "driver" && picked.length > 1) { setError("Dereva anapangiwa gari moja tu."); return; }
    setBusy(true); setError("");
    try {
      const body: { username: string; phone: string; role: TeamRole; vehicles: number[]; password?: string } = {
        username: username.trim(), phone: phone.trim(), role, vehicles: picked,
      };
      if (password) body.password = password;
      await updateTeamMember(member.id, body);
      onSaved();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <AppDialog title={`Hariri mtumiaji · ${member.username}`} onClose={onCancel} size="large">
    <form onSubmit={save} style={{ width: "100%" }}>
      <label>Jina la mtumiaji
        <input value={username} onChange={(e) => setUsername(e.target.value)} required />
      </label>
      <label>Simu
        <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="e.g. 0712345678" />
      </label>
      <label>Nenosiri jipya (acha tupu kama halibadilishwi)
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={6} />
      </label>
      <label>Aina ya akaunti
        <input value={role === "manager" ? "Manager" : "Driver"} readOnly />
      </label>
      <p className="hint">Manager na Driver ni akaunti tofauti. Ili mtu awe na majukumu yote mawili, sajili akaunti nyingine yenye username tofauti.</p>
      <p className="hint">{role === "driver" ? "Dereva anapangiwa gari moja." : "Manager anaweza kupangiwa magari kadhaa."}</p>
      <div className="pick-list">
        {vehicles.map((v) => (
          <label key={v.id} className="pick-item">
            <input type="checkbox" checked={picked.includes(v.id)} onChange={() => toggle(v.id)} />
            <span>{v.name}</span>
          </label>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button type="submit" disabled={busy}>{busy ? "Inahifadhi..." : "Hifadhi"}</button>
        <button type="button" className="ghost" onClick={onCancel}>Funga</button>
      </div>
    </form>
    </AppDialog>
  );
}

function initials(name: string): string {
  return name.split(/[\s._-]+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join("").toUpperCase() || "?";
}


function money(value: number): string { return `TSh ${(value || 0).toLocaleString("en-US")}`; }
function weekLabel(day: string): string {
  const date = new Date(day + "T00:00:00");
  if (Number.isNaN(date.getTime())) return day;
  const start = new Date(date); const dow = (start.getDay() + 6) % 7; start.setDate(start.getDate() - dow);
  const end = new Date(start); end.setDate(start.getDate() + 6);
  const fmt = (d: Date) => d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
  return `${fmt(start)} – ${fmt(end)}`;
}
function groupFormerIncome(rows: FormerDriverArchive["income"]) {
  const groups = new Map<string, { label: string; amount: number; count: number }>();
  rows.forEach((r) => {
    const key = `${r.record_month || r.day.slice(0, 7)}-${r.week_number ?? "?"}`;
    const label = `${r.record_month || r.day.slice(0, 7)} · Wiki ${r.week_number ?? "—"}`;
    const current = groups.get(key) || { label, amount: 0, count: 0 };
    current.amount += r.amount; current.count += 1; groups.set(key, current);
  });
  return [...groups.values()];
}
function groupFormerDebt(d: FormerDriverArchive) {
  const groups = new Map<string, { label: string; added: number; paid: number }>();
  d.debt_entries.forEach((entry) => {
    if (entry.type === "MONTH_CLOSE") return;
    const label = entry.week_number != null
      ? `${entry.month} · Wiki ${entry.week_number}`
      : weekLabel(entry.date);
    const key = entry.week_number != null ? `${entry.month}-${entry.week_number}` : `${label}-${entry.date.slice(0, 4)}`;
    const current = groups.get(key) || { label, added: 0, paid: 0 };
    current.added += entry.new_debt || 0;
    current.paid += entry.paid_debt || 0;
    groups.set(key, current);
  });
  return [...groups.values()];
}

export default function UsersPage({ vehicles, businessName, businessLogo }: { vehicles: Vehicle[]; businessName: string; businessLogo: string }) {
  const [team, setTeam] = useState<TeamMember[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [phone, setPhone] = useState("");
  const [managerProfileId, setManagerProfileId] = useState("");
  const [driverProfile, setDriverProfile] = useState({
    first_name: "", middle_name: "", last_name: "", identity_type: "nida" as "nida" | "licence",
    identity_number: "", residence: "", has_family: "" as "yes" | "no" | "",
    witness_name: "", witness_phone: "", witness_nida: "", witness_residence: "",
  });
  const [role, setRole] = useState<TeamRole>("manager");
  const [picked, setPicked] = useState<number[]>([]);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"ALL" | TeamRole>("ALL");
  const [showFormer, setShowFormer] = useState(false);
  const [formerDrivers, setFormerDrivers] = useState<FormerDriverArchive[]>([]);
  const [formerBusy, setFormerBusy] = useState(false);

  async function load() {
    try { setTeam(await listTeam()); setError(""); }
    catch (e) { setError((e as Error).message); }
  }
  useEffect(() => { load(); }, []);

  // A driver is assigned one vehicle; a manager can have several.
  function toggle(id: number) {
    setPicked((cur) => {
      if (role === "driver") return cur.includes(id) ? [] : [id];
      return cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
    });
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password.length < 10 || !/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/[0-9]/.test(password) || !/[^A-Za-z0-9]/.test(password)) { setError("Nenosiri dhaifu. Tumia angalau herufi 10, herufi kubwa na ndogo, namba na alama maalumu."); return; }
    if (password !== confirmPassword) { setError("Nenosiri na uthibitisho havifanani."); return; }
    if (role === "driver" && picked.length !== 1) { setError("Chagua bajaji moja kwa dereva."); return; }
    if (role === "manager" && Object.values(driverProfile).some((v) => v === "")) { setError("Jaza taarifa zote za Manager na shahidi."); return; }
    setBusy(true);
    try {
      await createTeamMember({
        username: username.trim(), password, role, phone: phone.trim(), vehicles: picked,
        ...(role === "manager" ? {
          ...driverProfile,
          has_family: driverProfile.has_family === "yes",
        } : {}),
        ...(role === "driver" && managerProfileId ? { manager_profile_id: Number(managerProfileId) } : {}),
      });
      setNotice("Mtumiaji amesajiliwa.");
      setUsername(""); setPassword(""); setConfirmPassword(""); setPhone(""); setPicked([]); setManagerProfileId("");
      setDriverProfile({ first_name: "", middle_name: "", last_name: "", identity_type: "nida", identity_number: "", residence: "", has_family: "", witness_name: "", witness_phone: "", witness_nida: "", witness_residence: "" });
      setError("");
      setShowAdd(false);
      load();
    } catch (err) { setNotice(""); setError((err as Error).message); }
    finally { setBusy(false); }
  }

  async function loadFormerDrivers() {
    setFormerBusy(true);
    try { setFormerDrivers(await listFormerDrivers()); setError(""); }
    catch (e) { setError((e as Error).message); }
    finally { setFormerBusy(false); }
  }

  async function remove(m: TeamMember) {
    if (!confirm(`Sitisha akaunti ya ${m.username}? Historia na madeni yake vitahifadhiwa kwenye Madereva wa Zamani.`)) return;
    try { await deleteTeamMember(m.id); setNotice("Akaunti imesitishwa; historia imehifadhiwa."); setError(""); load(); }
    catch (err) { setNotice(""); setError((err as Error).message); }
  }

  const managers = team.filter((m) => m.role === "manager").length;
  const drivers = team.filter((m) => m.role === "driver").length;
  const assignedDriverVehicleIds = new Set(team.filter((m) => m.role === "driver").flatMap((m) => m.vehicles.map((v) => v.id)));
  const availableVehicles = role === "driver" ? vehicles.filter((v) => !assignedDriverVehicleIds.has(v.id)) : vehicles;
  const managerAccounts = team.filter((m) => m.role === "manager" && Boolean(
    m.first_name && m.middle_name && m.last_name && m.identity_type && m.identity_number &&
    m.residence && m.has_family !== null && m.has_family !== undefined && m.witness_name &&
    m.witness_phone && m.witness_nida && m.witness_residence
  ));

  // Search looks at name, phone and vehicle names.
  const q = search.trim().toLowerCase();
  const shown = team.filter((m) => {
    if (roleFilter !== "ALL" && m.role !== roleFilter) return false;
    if (!q) return true;
    const text = [m.username, m.phone, ...m.vehicles.map((v) => v.name)].join(" ").toLowerCase();
    return text.includes(q);
  });

  if (showFormer) return (
    <div className="up up-former-page">
      <header className="up-head">
        <button type="button" className="up-page-back" onClick={() => setShowFormer(false)}>← Rudi Users</button>
        <div><h2>Madereva wa Zamani</h2><p>Historia ya mapato, madeni na malipo</p></div>
        <span className="up-head-mark">360°</span>
      </header>
        <section className="up-former">
          <h3>Madereva wa Zamani</h3>
          <p>Historia ya mapato, madeni na malipo kwa kila kipindi cha kazi.</p>
          {formerBusy && <p>Inapakia kumbukumbu...</p>}
          {!formerBusy && formerDrivers.length === 0 && <p className="up-empty">Hakuna kipindi cha dereva kilichofungwa.</p>}
          {formerDrivers.map((d) => {
            const weeklyIncome = groupFormerIncome(d.income);
            const weeklyDebt = groupFormerDebt(d);
            return <article key={d.id} className="up-former-driver">
              <div className="up-former-driver-head">
                <div><b className="up-name">{d.driver_name || "Dereva asiye na jina"}</b><span className="up-line">🛺 {d.vehicle_name} · {d.phone || "Simu haijawekwa"}</span><span className="up-line">{d.from_date} hadi {d.to_date}{d.reason ? ` · ${d.reason}` : ""}</span></div>
                <span className="up-period-tag">Kipindi kimefungwa</span>
              </div>
              <div className="up-former-kpis">
                <div className="up-kpi paid"><small>Jumla aliyolipa</small><b>{money(d.payments)}</b><span>Malipo ya deni</span></div>
                <div className="up-kpi owed"><small>Anachodaiwa</small><b>{money(d.balance)}</b><span>Salio la deni</span></div>
                <div className="up-kpi income"><small>Jumla ya mapato</small><b>{money(d.income.reduce((n, x) => n + x.amount, 0))}</b><span>{d.income.length} rekodi</span></div>
                <div className="up-kpi debt"><small>Madeni yaliyoongezwa</small><b>{money(d.debt_added)}</b><span>Jumla ya deni</span></div>
              </div>
              <section className="up-week-section"><h4>Income table · Mapato kwa wiki</h4>
                <div className="up-table-wrap"><table className="up-week-table"><thead><tr><th>Mwezi / Wiki</th><th>Rekodi</th><th>Mapato</th></tr></thead><tbody>
                  {weeklyIncome.length ? weeklyIncome.map((w) => <tr key={w.label}><td>{w.label}</td><td>{w.count}</td><td>{money(w.amount)}</td></tr>) : <tr><td colSpan={3}>Hakuna mapato yaliyorekodiwa.</td></tr>}
                </tbody><tfoot><tr><th colSpan={2}>Jumla ya mapato</th><th>{money(d.income.reduce((n, x) => n + x.amount, 0))}</th></tr></tfoot></table></div>
              </section>
              <section className="up-week-section"><h4>Debt table · Madeni na marejesho kwa wiki</h4>
                <div className="up-table-wrap"><table className="up-week-table"><thead><tr><th>Wiki</th><th>Deni jipya</th><th>Amelipa</th></tr></thead><tbody>
                  {weeklyDebt.length ? weeklyDebt.map((w) => <tr key={w.label}><td>{w.label}</td><td>{money(w.added)}</td><td>{money(w.paid)}</td></tr>) : <tr><td colSpan={3}>Hakuna madeni au marejesho.</td></tr>}
                </tbody><tfoot><tr><th>Jumla</th><th>{money(d.debt_added)}</th><th>{money(d.payments)}</th></tr></tfoot></table></div>
              </section>
              <details className="up-former-details"><summary>Angalia maelezo ya miamala</summary><div className="up-former-records">
                <b>Madeni yaliyoongezwa</b>{d.manual_debts.map((x) => <div key={x.id}>{x.day} · {x.kind} · {money(x.amount)} · {x.note}</div>)}
                <b>Malipo ya deni</b>{d.manual_payments.map((x) => <div key={x.id}>{x.day} · {money(x.amount)} · {x.note}</div>)}
                <b>Malipo kupitia rekodi za malipo</b>{d.debt_payments.map((x) => <div key={x.id}>{x.day} · {money(x.amount)} · {x.note}</div>)}
              </div></details>
            </article>;
          })}
        </section>
      )}


    </div>
  );

  return (
    <div className="up">
      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}

      <header className="up-head">
        <span className="up-head-ico">👥</span>
        <div><h2>Users</h2><p>Manage your team members</p></div>
        <span className="up-head-mark">360°</span>
      </header>

      <section className="up-stats">
        <div className="up-stat blue"><span className="up-stat-ico">♟</span><div><b>{managers}</b><small>Managers</small></div></div>
        <div className="up-stat orange"><span className="up-stat-ico">🛺</span><div><b>{drivers}</b><small>Drivers</small></div></div>
        <div className="up-stat green"><span className="up-stat-ico">👥</span><div><b>{team.length}</b><small>Total Users</small></div></div>
      </section>

      <div className="up-primary-actions">
        <button type="button" className="up-former-toggle" onClick={() => { setShowFormer(true); loadFormerDrivers(); }}>
          <span>◷</span>{showFormer ? "Funga Madereva wa Zamani" : "Madereva wa Zamani"}<b>›</b>
        </button>
        <button type="button" className="up-add" onClick={() => setShowAdd((s) => !s)} aria-expanded={showAdd}>
          <span>♟＋</span>{showAdd ? "Funga fomu" : "Ongeza Mtumiaji"}<b>›</b>
        </button>
      </div>

      {showAdd && (
        <AppDialog title="Sajili Manager au Driver" onClose={() => setShowAdd(false)} size="large">
          <form onSubmit={submit}>
            <section className="driver-registration-details">
              <h3>Hatua ya 1 · Taarifa binafsi</h3>
              {role === "manager" ? <>
                <label>Jina la kwanza<input value={driverProfile.first_name} onChange={(e) => setDriverProfile((p) => ({ ...p, first_name: e.target.value }))} required /></label>
                <label>Jina la kati<input value={driverProfile.middle_name} onChange={(e) => setDriverProfile((p) => ({ ...p, middle_name: e.target.value }))} required /></label>
                <label>Jina la mwisho<input value={driverProfile.last_name} onChange={(e) => setDriverProfile((p) => ({ ...p, last_name: e.target.value }))} required /></label>
                <label>Namba ya simu<input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="0712345678" required /></label>
                <label>Aina ya kitambulisho<select value={driverProfile.identity_type} onChange={(e) => setDriverProfile((p) => ({ ...p, identity_type: e.target.value as "nida" | "licence" }))}><option value="nida">NIDA</option><option value="licence">Leseni ya udereva</option></select></label>
                <label>Namba ya NIDA / Leseni<input value={driverProfile.identity_number} onChange={(e) => setDriverProfile((p) => ({ ...p, identity_number: e.target.value }))} required /></label>
                <label>Anapoishi<input value={driverProfile.residence} onChange={(e) => setDriverProfile((p) => ({ ...p, residence: e.target.value }))} required /></label>
                <label>Ana familia?<select value={driverProfile.has_family} onChange={(e) => setDriverProfile((p) => ({ ...p, has_family: e.target.value as "yes" | "no" | "" }))} required><option value="">Chagua jibu</option><option value="no">Hapana</option><option value="yes">Ndiyo</option></select></label>
                <h3>Taarifa za shahidi</h3>
                <label>Majina kamili ya shahidi<input value={driverProfile.witness_name} onChange={(e) => setDriverProfile((p) => ({ ...p, witness_name: e.target.value }))} required /></label>
                <label>Simu ya shahidi<input value={driverProfile.witness_phone} onChange={(e) => setDriverProfile((p) => ({ ...p, witness_phone: e.target.value }))} required /></label>
                <label>NIDA ya shahidi<input value={driverProfile.witness_nida} onChange={(e) => setDriverProfile((p) => ({ ...p, witness_nida: e.target.value }))} required /></label>
                <label>Anapoishi shahidi<input value={driverProfile.witness_residence} onChange={(e) => setDriverProfile((p) => ({ ...p, witness_residence: e.target.value }))} required /></label>
              </> : <>
                <label>Namba ya simu<input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="0712345678" required /></label>
                <label>Unganisha na taarifa za Manager (hiari)
                  <select value={managerProfileId} onChange={(e) => setManagerProfileId(e.target.value)}>
                    <option value="">Dereva wa kawaida / hakuna Manager account</option>
                    {managerAccounts.map((m) => <option key={m.id} value={m.id}>{m.full_name || m.username} (@{m.username})</option>)}
                  </select>
                </label>
                <p className="hint">Ukiunganisha, taarifa binafsi zilizohifadhiwa kwenye Manager zitatumika; hazitajazwa tena.</p>
              </>}
            </section>
            <section className="driver-registration-details">
              <h3>Hatua ya 2 · Taarifa za akaunti</h3>
              <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="mfano: hemed" required autoComplete="off" /></label>
              <label>Password (angalau herufi 10)
                <div className="password-field"><input type={showPassword ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)} required minLength={10} autoComplete="new-password" /><button type="button" className="password-eye" onClick={() => setShowPassword((v) => !v)} aria-label={showPassword ? "Ficha nenosiri" : "Onyesha nenosiri"}>{showPassword ? "🙈" : "👁️"}</button></div>
              </label>
              <p className="hint">Tumia herufi kubwa na ndogo, namba na alama maalumu (mfano ! @ #).</p>
              <label>Thibitisha Password
                <div className="password-field"><input type={showConfirmPassword ? "text" : "password"} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} required minLength={10} autoComplete="new-password" /><button type="button" className="password-eye" onClick={() => setShowConfirmPassword((v) => !v)} aria-label={showConfirmPassword ? "Ficha nenosiri" : "Onyesha nenosiri"}>{showConfirmPassword ? "🙈" : "👁️"}</button></div>
              </label>
              <label>Role
                <select value={role} onChange={(e) => { setRole(e.target.value as TeamRole); setPicked([]); setManagerProfileId(""); }}>
                  <option value="manager">Manager</option><option value="driver">Driver</option>
                </select>
              </label>
              <p className="hint">{role === "driver" ? "Dereva anapangiwa bajaji moja." : "Manager anaweza kupangiwa magari kadhaa."}</p>
            </section>
            <section className="driver-registration-details">
              <h3>Hatua ya 3 · Gari</h3>
              <div className="pick-list">
                {availableVehicles.length === 0 && <p className="empty">{role === "driver" ? "Hakuna bajaji isiyopangiwa dereva." : "Hakuna gari bado."}</p>}
                {availableVehicles.map((v) => <label key={v.id} className="pick-item"><input type="checkbox" checked={picked.includes(v.id)} onChange={() => toggle(v.id)} /><span>{v.name}</span></label>)}
              </div>
            </section>
            <button type="submit" disabled={busy}>{busy ? "Inasajili..." : "Sajili Mtumiaji"}</button>
          </form>       </AppDialog>
      )}

-item">
                  <input type="checkbox" checked={picked.includes(v.id)} onChange={() => toggle(v.id)} />
                  <span>{v.name}</span>
                </label>
              ))}
            </div>
            <button type="submit" disabled={busy}>{busy ? "Inasajili..." : "Sajili Mtumiaji"}</button>
          </form>
        </AppDialog>
      )}

      {showFormer && (
        <section className="up-former">
          <h3>Madereva wa Zamani</h3>
          <p>Historia ya mapato, madeni na malipo kwa kila kipindi cha kazi.</p>
          {formerBusy && <p>Inapakia kumbukumbu...</p>}
          {!formerBusy && formerDrivers.length === 0 && <p className="up-empty">Hakuna kipindi cha dereva kilichofungwa.</p>}
          {formerDrivers.map((d) => {
            const weeklyIncome = groupFormerIncome(d.income);
            const weeklyDebt = groupFormerDebt(d);
            return <article key={d.id} className="up-former-driver">
              <div className="up-former-driver-head">
                <div><b className="up-name">{d.driver_name || "Dereva asiye na jina"}</b><span className="up-line">🛺 {d.vehicle_name} · {d.phone || "Simu haijawekwa"}</span><span className="up-line">{d.from_date} hadi {d.to_date}{d.reason ? ` · ${d.reason}` : ""}</span></div>
                <span className="up-period-tag">Kipindi kimefungwa</span>
              </div>
              <div className="up-former-kpis">
                <div className="up-kpi paid"><small>Jumla aliyolipa</small><b>{money(d.payments)}</b><span>Malipo ya deni</span></div>
                <div className="up-kpi owed"><small>Anachodaiwa</small><b>{money(d.balance)}</b><span>Salio la deni</span></div>
                <div className="up-kpi income"><small>Jumla ya mapato</small><b>{money(d.income.reduce((n, x) => n + x.amount, 0))}</b><span>{d.income.length} rekodi</span></div>
                <div className="up-kpi debt"><small>Madeni yaliyoongezwa</small><b>{money(d.debt_added)}</b><span>Jumla ya deni</span></div>
              </div>
              <section className="up-week-section"><h4>Income table · Mapato kwa wiki</h4>
                <div className="up-table-wrap"><table className="up-week-table"><thead><tr><th>Mwezi / Wiki</th><th>Rekodi</th><th>Mapato</th></tr></thead><tbody>
                  {weeklyIncome.length ? weeklyIncome.map((w) => <tr key={w.label}><td>{w.label}</td><td>{w.count}</td><td>{money(w.amount)}</td></tr>) : <tr><td colSpan={3}>Hakuna mapato yaliyorekodiwa.</td></tr>}
                </tbody><tfoot><tr><th colSpan={2}>Jumla ya mapato</th><th>{money(d.income.reduce((n, x) => n + x.amount, 0))}</th></tr></tfoot></table></div>
              </section>
              <section className="up-week-section"><h4>Debt table · Madeni na marejesho kwa wiki</h4>
                <div className="up-table-wrap"><table className="up-week-table"><thead><tr><th>Wiki</th><th>Deni jipya</th><th>Amelipa</th></tr></thead><tbody>
                  {weeklyDebt.length ? weeklyDebt.map((w) => <tr key={w.label}><td>{w.label}</td><td>{money(w.added)}</td><td>{money(w.paid)}</td></tr>) : <tr><td colSpan={3}>Hakuna madeni au marejesho.</td></tr>}
                </tbody><tfoot><tr><th>Jumla</th><th>{money(d.debt_added)}</th><th>{money(d.payments)}</th></tr></tfoot></table></div>
              </section>
              <details className="up-former-details"><summary>Angalia maelezo ya miamala</summary><div className="up-former-records">
                <b>Madeni yaliyoongezwa</b>{d.manual_debts.map((x) => <div key={x.id}>{x.day} · {x.kind} · {money(x.amount)} · {x.note}</div>)}
                <b>Malipo ya deni</b>{d.manual_payments.map((x) => <div key={x.id}>{x.day} · {money(x.amount)} · {x.note}</div>)}
                <b>Malipo kupitia rekodi za malipo</b>{d.debt_payments.map((x) => <div key={x.id}>{x.day} · {money(x.amount)} · {x.note}</div>)}
              </div></details>
            </article>;
          })}
        </section>
      )}

      <div className="up-tools">
        <label className="up-search">
          <span>🔍</span>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, phone or vehicle..."
            aria-label="Search"
          />
        </label>
        <select className="up-filter" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value as "ALL" | TeamRole)} aria-label="Role">
          <option value="ALL">All Roles</option>
          <option value="manager">Managers</option>
          <option value="driver">Drivers</option>
        </select>
      </div>

      <ul className="up-list">
        {team.length === 0 && <li className="up-empty">Bado hujasajili mtu yeyote</li>}
        {team.length > 0 && shown.length === 0 && <li className="up-empty">Hakuna mtumiaji aliyepatikana</li>}
        {shown.map((m) => (
          <li key={m.id} className={"up-card " + m.role}>
            {editingId === m.id ? (
              <div className="up-editor">
                <TeamEditor
                  member={m}
                  vehicles={vehicles.filter((v) => !assignedDriverVehicleIds.has(v.id) || m.vehicles.some((mv) => mv.id === v.id))}
                  onSaved={() => { setEditingId(null); setNotice("Mabadiliko yamehifadhiwa."); load(); }}
                  onCancel={() => setEditingId(null)}
                />
              </div>
            ) : (
              <div className="up-row">
                <span className={"up-avatar " + m.role} aria-hidden="true">{initials(m.username)}</span>
                <div className="up-info">
                  <b className="up-name">{m.full_name || m.username}</b><span className="up-line">@{m.username}</span>
                  <span className="up-line">📞 {m.phone || "—"}</span>
                  <span className="up-line">🚘 {m.vehicles.length ? m.vehicles.map((v) => v.name).join(", ") : "Hakuna gari"}</span>
                  {m.role === "driver" && m.manager_profile_username && <span className="up-line">Akaunti ya Manager: @{m.manager_profile_username}</span>}
                </div>
                <div className="up-side">
                  <span className={"up-badge " + m.role}>{m.role === "manager" ? "Manager" : "Driver"}</span>
                  <div className="up-actions">
                    <button type="button" className="up-btn edit" aria-label={`Hariri ${m.username}`}
                      onClick={() => { setEditingId(m.id); setNotice(""); }}>✏️</button>
                    <button type="button" className="up-btn del" aria-label={`Sitisha ${m.username}`}
                      onClick={() => remove(m)}>⏸️</button>
                  </div>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>

      <footer className="up-foot">
        <span className="up-foot-ico">👥</span>
        <div>
          <b>Total Users: {team.length}</b>
          <small>{managers} Managers, {drivers} Drivers</small>
        </div>
        <span className="up-brand">{businessLogo ? <img src={businessLogo} alt="" /> : null}<span>{businessName || "Usafiri360"}<em>Usimamizi wa timu</em></span></span>
      </footer>
    </div>
  );
}
