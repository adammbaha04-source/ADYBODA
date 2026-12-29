import { useCallback, useEffect, useState } from "react";
import { deleteVehicle, getMe, listVehicles, type MeProfile } from "./api";
import { currentMonth } from "./format";
import { applyAppearance } from "./theme";
import { asRole, canOpen, menuFor, ROLE_NAME, type View } from "./roles";
import VehicleDetail from "./VehicleDetail";
import VehiclesPage, { type PeriodSel } from "./VehiclesPage";
import AssetsPage from "./AssetsPage";
import FinancialPositionPage from "./FinancialPositionPage";
import ExpensesPage from "./ExpensesPage";
import BudgetPage from "./BudgetPage";
import ServicePage from "./ServicePage";
import MaintenancePage from "./MaintenancePage";
import MaintenanceAlerts from "./MaintenanceAlerts";
import DebtPage from "./DebtPage";
import ChallengesPage from "./ChallengesPage";
import ReportsPage from "./ReportsPage";
import UsersPage from "./UsersPage";
import ProfilePage from "./ProfilePage";
import SettingsPage from "./SettingsPage";
import Analytics from "./Analytics"; // <-- IMPORT MPYA YA ANALYTICS
import AIChatPage from "./AIChatPage"; // <-- ChartBot kwenye menyu
import FleetTools from "./FleetTools";
import NotificationBell from "./NotificationBell";
import ModernUX from "./ModernUX";
import PeriodBar from "./PeriodBar"; // <-- upau MMOJA wa mwezi/wiki
import "./appbar.css"; // <-- muonekano mpya wa upau wa juu (menyu + picha)
import "./desktop-responsive.css"; // Desktop layout; phone layout remains unchanged
import type { Vehicle } from "./types";

// Pages that do not use the month/period bar.
const NO_PERIOD: View[] = ["profile", "settings", "assets", "financial", "changamoto", "users", "chatbot", "tools", "maintenance"];
// Pages that also use the week choice (Mwezi / Wiki).
const WEEK_VIEWS: View[] = ["vehicles", "debt"];

export default function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vehiclesLoading, setVehiclesLoading] = useState(true);
  const [vehicleId, setVehicleId] = useState<number | null>(null);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [month, setMonth] = useState(currentMonth());
  const [view, setView] = useState<View>("vehicles");
  const [menuOpen, setMenuOpen] = useState(false);
  const [debtMenuOpen, setDebtMenuOpen] = useState(false);
  const [debtSection, setDebtSection] = useState<"owner" | "drivers">("owner");
  const [tick, setTick] = useState(0);
  const [error, setError] = useState("");
  const [me, setMe] = useState<MeProfile | null>(null);
  const [avatarOpen, setAvatarOpen] = useState(false);
  const [connectionOnline, setConnectionOnline] = useState(() => typeof navigator === "undefined" ? true : navigator.onLine);
  const [periodMode, setPeriodMode] = useState<"month" | "week">("month");
  const [week, setWeek] = useState(1);

  const role = asRole(me?.role);
  // Until the profile is loaded we show no menu items, so nobody sees the wrong menu for a moment.
  const menu = me ? menuFor(role) : [];
  const canManageVehicles = role === "owner";

  const detail = vehicles.find((v) => v.id === detailId) ?? null;

  const loadVehicles = useCallback(() => {
    listVehicles()
      .then((v) => { setVehicles(v); setVehicleId((cur) => cur ?? (v.length ? v[0].id : null)); })
      .catch((e: Error) => setError(e.message))
      .finally(() => setVehiclesLoading(false));
  }, []);

  useEffect(() => { loadVehicles(); }, [loadVehicles]);

  // Apply the user's saved appearance and learn the role as soon as the app opens.
  useEffect(() => {
    getMe().then((p) => { setMe(p); applyAppearance(p); }).catch(() => { /* keep defaults if offline */ });
  }, []);

  // Open the maintenance calendar when a push notification deep-links into the app.
  useEffect(() => {
    if (!me) return;
    const params = new URLSearchParams(window.location.search);
    if (params.has("maintenance") && canOpen(role, "maintenance")) {
      setView("maintenance");
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [me, role]);

  // If the open page is not allowed for this role, go back to Vehicles.
  useEffect(() => {
    if (me && !canOpen(role, view)) setView("vehicles");
  }, [me, role, view]);

  const bump = useCallback(() => setTick((t) => t + 1), []);

  function goDebtSection(section: "owner" | "drivers") {
    setDebtSection(section);
    setView("debt");
    setMenuOpen(false);
    setAvatarOpen(false);
    setDetailId(null);
  }

  function go(v: View) {
    setView(v);
    setMenuOpen(false);
    setAvatarOpen(false);
    if (v !== "vehicles") setDetailId(null);
  }

  async function removeVehicle(v: Vehicle) {
    if (!confirm(`Futa gari ${v.name}? Historia yake yote itafutwa.`)) return;
    try {
      await deleteVehicle(v.id);
      if (vehicleId === v.id) setVehicleId(null);
      if (detailId === v.id) setDetailId(null);
      loadVehicles();
      bump();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const hasWeek5 = vehicles.some((v) => v.include_week5);
  const weeks = hasWeek5 ? [1, 2, 3, 4, 5] : [1, 2, 3, 4];
  const period: PeriodSel = { mode: periodMode, week };
  const initial = (me?.full_name || me?.username || "A").charAt(0).toUpperCase();
  const avatarSrc = me?.avatar || "";
  const drawerName = me?.business_name || me?.full_name || "Usafiri360";

  const showPeriodBar = !NO_PERIOD.includes(view) && !(view === "vehicles" && detail);

  function logout() {
    onLogout();
  }

  return (
    <div className="app">
      {menuOpen && <div className="backdrop" onClick={() => setMenuOpen(false)} />}
      <aside className={"drawer" + (menuOpen ? " open" : "")}>
        <div className="drawer-head">
          <div className="drawer-brand-logo">{me?.business_logo ? <img src={me.business_logo} alt="Logo ya biashara" /> : <span>{drawerName.charAt(0).toUpperCase()}</span>}</div>
          <div className="drawer-brand-copy">
            <div className="dname">{drawerName}</div>
            <div className="drole">{ROLE_NAME[role]}</div>
          </div>
        </div>
        <nav>
          {menu.map((m) => m.key === "debt" ? (
            <div key={m.key} className="drawer-group">
              <button type="button" className={"item" + (view === "debt" ? " active" : "")} aria-expanded={debtMenuOpen} onClick={() => setDebtMenuOpen((open) => !open)}>
                <span className="ico">{m.icon}</span>{m.label}<span className="drawer-sub-arrow">{debtMenuOpen ? "⌃" : "⌄"}</span>
              </button>
              {debtMenuOpen && (
                <div className="drawer-submenu">
                  <button type="button" className={"drawer-subitem" + (view === "debt" && debtSection === "owner" ? " active" : "")} onClick={() => goDebtSection("owner")}><span>↳</span> Madeni Yangu</button>
                  <button type="button" className={"drawer-subitem" + (view === "debt" && debtSection === "drivers" ? " active" : "")} onClick={() => goDebtSection("drivers")}><span>↳</span> Madeni ya Madereva</button>
                </div>
              )}
            </div>
          ) : (
            <button key={m.key} className={"item" + (view === m.key ? " active" : "")} onClick={() => go(m.key)}>
              <span className="ico">{m.icon}</span>{m.label}
            </button>
          ))}
        </nav>
        <button className="logout-btn" onClick={onLogout}>Logout</button>
      </aside>

      <header className="ab">
        <button type="button" className="ab-menu" aria-label="Menyu" onClick={() => setMenuOpen(true)}>
          <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" fill="none" />
          </svg>
        </button>
        <div className="ab-title">{view === "debt" ? (debtSection === "owner" ? "Madeni Yangu" : "Madeni ya Madereva") : menu.find((m) => m.key === view)?.label ?? ""}</div>
        <div className="ab-actions">
          <NotificationBell vehicles={vehicles} onOpenMaintenance={() => go("maintenance")} />
          <ModernUX vehicles={vehicles} menu={menu} onNavigate={go} onOnlineChange={setConnectionOnline} onOpenVehicle={(v) => { setDetailId(v.id); setView("vehicles"); }} />
          <div className="ab-user">
          <button type="button" className="ab-avatar" aria-label="Akaunti yangu" onClick={() => setAvatarOpen((v) => !v)}>
            {avatarSrc ? <img src={avatarSrc} alt="" /> : <span>{initial}</span>}
          </button>
          <span className={"ab-status-dot " + (connectionOnline ? "online" : "offline")} role="status" aria-label={connectionOnline ? "Online" : "Offline"} title={connectionOnline ? "Online" : "Offline"} />
          {avatarOpen && (
            <div className="avatar-menu">
              <div className="am-name">{me?.full_name || me?.username || "Mtumiaji"}</div>
              <div className="am-mail">{me?.email || me?.username}</div>
              <span className="am-role">{ROLE_NAME[role]}</span>
              <button className="am-item" onClick={() => go("profile")}>👤 My Profile</button>
              <button className="am-item red" onClick={logout}>🚪 Logout</button>
            </div>
          )}
          </div>
        </div>
      </header>

      <div className="wrap">
        {error && <p className="error">{error}</p>}

        {/* Upau MMOJA wa mwezi kwa kurasa zote. Wiki inaonekana kwenye Vehicles na Deni tu. */}
        {showPeriodBar && (
          <PeriodBar
            month={month}
            onMonth={setMonth}
            showWeek={WEEK_VIEWS.includes(view)}
            mode={periodMode}
            onMode={setPeriodMode}
            week={week}
            weeks={weeks}
            onWeek={setWeek}
          />
        )}

        {view === "vehicles" && !detail && role !== "driver" && <MaintenanceAlerts onOpen={() => go("maintenance")} />}

        {view === "vehicles" && detail && (
          <VehicleDetail
            vehicle={detail}
            allVehicles={vehicles}
            role={role}
            month={month}
            onBack={() => setDetailId(null)}
            onMonthChange={setMonth}
            onChanged={() => { loadVehicles(); bump(); }}
            onDeleted={() => { setDetailId(null); loadVehicles(); bump(); }}
          />
        )}
        {view === "vehicles" && !detail && vehiclesLoading ? <div className="ux-skeleton-grid" aria-label="Inapakia magari"><div className="ux-skeleton-card"><i/><i/><i/><i/></div><div className="ux-skeleton-card"><i/><i/><i/><i/></div></div> : null}

        {view === "vehicles" && !detail && !vehiclesLoading && (
          <VehiclesPage
            vehicles={vehicles}
            canManage={canManageVehicles}
            month={month}
            tick={tick}
            period={period}
            onMonthChange={setMonth}
            onPeriodModeChange={setPeriodMode}
            onWeekChange={setWeek}
            onUpdated={() => { loadVehicles(); bump(); }}
            onOpen={(v) => setDetailId(v.id)}
            onDelete={(v) => removeVehicle(v)}
            onAdded={() => { loadVehicles(); bump(); }}
          />
        )}

        {view === "assets" && role === "owner" && <AssetsPage />}
        {view === "financial" && role === "owner" && <FinancialPositionPage />}
        {view === "income" && <ExpensesPage month={month} />}
        {view === "budget" && <BudgetPage month={month} vehicles={vehicles} />}
        {view === "service" && <ServicePage vehicles={vehicles} month={month} />}
        {view === "maintenance" && <MaintenancePage vehicles={vehicles} canManage={role !== "driver"} />}
        {view === "debt" && <DebtPage vehicles={vehicles} month={month} period={period} section={debtSection} />}
        {view === "changamoto" && <ChallengesPage vehicles={vehicles} role={role} />}

        {/* HAPA NDIPO ANALYTICS INAPOINGIA BADALA YA REPORTS ZA GRAFYS */}
        {view === "grafu" && <Analytics vehicles={vehicles} month={month} />}

        {/* ChartBot: inafunguka mtu akibonyeza menyu, na kufunga kunarudi Vehicles */}
        {view === "chatbot" && <AIChatPage vehicles={vehicles} month={month} onClose={() => go("vehicles")} />}

        {view === "ripoti" && <ReportsPage vehicles={vehicles} month={month} onMonthChange={setMonth} onOpenAssets={() => go("assets")} onOpenFinancial={() => go("financial")} />}
        {view === "users" && <UsersPage vehicles={vehicles} businessName={me?.business_name || "Usafiri360"} businessLogo={me?.business_logo || ""} />}
        {view === "tools" && <FleetTools vehicles={vehicles} />}
        {view === "profile" && <ProfilePage onChanged={(p) => applyAppearance(p)} />}
        {view === "settings" && <SettingsPage onLogout={onLogout} />}
      </div>
    </div>
  );
}
