import { useEffect, useMemo, useState } from "react";
import type { Vehicle } from "./types";
import type { MenuItem, View } from "./roles";
import "./modern-ux.css";

type Props = {
  vehicles: Vehicle[];
  menu: MenuItem[];
  onNavigate: (view: View) => void;
  onOpenVehicle: (vehicle: Vehicle) => void;
};

export default function ModernUX({ vehicles, menu, onNavigate, onOpenVehicle }: Props) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [online, setOnline] = useState(() => typeof navigator === "undefined" ? true : navigator.onLine);
  const [compact, setCompact] = useState(() => {
    try { return localStorage.getItem("adybajaj_compact_ui") === "1"; } catch { return false; }
  });

  useEffect(() => {
    const onlineNow = () => setOnline(true);
    const offlineNow = () => setOnline(false);
    window.addEventListener("online", onlineNow);
    window.addEventListener("offline", offlineNow);
    return () => {
      window.removeEventListener("online", onlineNow);
      window.removeEventListener("offline", offlineNow);
    };
  }, []);

  useEffect(() => {
    document.body.classList.toggle("ux-compact", compact);
    try { localStorage.setItem("adybajaj_compact_ui", compact ? "1" : "0"); } catch { /* storage may be unavailable */ }
    return () => document.body.classList.remove("ux-compact");
  }, [compact]);

  useEffect(() => {
    if (!searchOpen) setQuery("");
  }, [searchOpen]);

  // Ctrl/Cmd + K opens global search; Escape closes the active overlay.
  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
        setQuickOpen(false);
      } else if (event.key === "Escape") {
        setSearchOpen(false);
        setQuickOpen(false);
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  const results = useMemo(() => {
    const q = query.trim().toLocaleLowerCase();
    if (!q) return [
      ...vehicles.slice(0, 4).map((vehicle) => ({ kind: "vehicle" as const, label: vehicle.name, hint: "Gari", vehicle })),
      ...menu.slice(0, 4).map((item) => ({ kind: "page" as const, label: item.label, hint: "Ukurasa", view: item.key })),
    ];
    return [
      ...vehicles.flatMap((vehicle) => {
        const driver = vehicle.driver_periods?.find((period) =>
          [period.driver_name, period.phone].some((value) => (value || "").toLocaleLowerCase().includes(q))
        );
        const searchable = [vehicle.name, vehicle.vehicle_type, String(vehicle.id)]
          .some((value) => (value || "").toLocaleLowerCase().includes(q));
        return searchable || driver
          ? [{ kind: "vehicle" as const, label: vehicle.name, hint: driver ? `Gari · Dereva: ${driver.driver_name}` : `Gari · ${vehicle.vehicle_type || "Bajaji"}`, vehicle }]
          : [];
      }),
      ...menu.filter((m) => m.label.toLocaleLowerCase().includes(q) || m.key.toLocaleLowerCase().includes(q)).map((item) => ({ kind: "page" as const, label: item.label, hint: "Ukurasa", view: item.key })),
    ].slice(0, 12);
  }, [query, vehicles, menu]);

  const shortcuts = ([
    { view: "service", icon: "🔧", label: "Service", tone: "service" },
    { view: "income", icon: "💵", label: "Matumizi", tone: "income" },
    { view: "debt", icon: "📉", label: "Madeni", tone: "debt" },
    { view: "changamoto", icon: "⚠️", label: "Changamoto", tone: "challenge" },
  ] satisfies { view: View; icon: string; label: string; tone: string }[])
    .filter((item) => menu.some((m) => m.key === item.view));

  return (
    <>
      <button type="button" className="ux-search-trigger" aria-label="Tafuta" title="Global Search" onClick={() => setSearchOpen(true)}>
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.8" fill="none" stroke="currentColor" strokeWidth="2"/><path d="m16 16 5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg>
      </button>

      <div className="ux-connection" role="status" aria-live="polite">
        <span className={online ? "is-online" : "is-offline"}/>
        {online ? "Online" : "Offline"}
      </div>

      <button type="button" className={"ux-quick-toggle" + (quickOpen ? " active" : "")} aria-label="Quick actions" aria-expanded={quickOpen} onClick={() => setQuickOpen((v) => !v)}>
        <span>{quickOpen ? "×" : "+"}</span>
      </button>

      {quickOpen && (
        <>
          <button className="ux-sheet-backdrop" aria-label="Funga quick actions" onClick={() => setQuickOpen(false)}/>
          <section className="ux-quick-sheet" aria-label="Quick actions">
            <div className="ux-sheet-grip"/>
            <div className="ux-sheet-heading"><div><b>Quick Actions</b><small>Fungua sehemu unayotumia mara nyingi</small></div><span>⚡</span></div>
            <div className="ux-quick-grid">
              {shortcuts.map((item) => (
                <button key={item.view} type="button" className={"ux-quick-item " + item.tone} onClick={() => { setQuickOpen(false); onNavigate(item.view); }}>
                  <span>{item.icon}</span><b>{item.label}</b><i>›</i>
                </button>
              ))}
            </div>
            <label className="ux-compact-option">
              <span><b>Compact mode</b><small>Punguza nafasi kati ya vipengele</small></span>
              <input type="checkbox" checked={compact} onChange={(e) => setCompact(e.target.checked)}/>
            </label>
          </section>
        </>
      )}

      {searchOpen && (
        <div className="ux-search-overlay" role="dialog" aria-modal="true" aria-label="Global search" onMouseDown={(e) => { if (e.target === e.currentTarget) setSearchOpen(false); }}>
          <section className="ux-search-modal">
            <div className="ux-search-box">
              <svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.8" fill="none" stroke="currentColor" strokeWidth="2"/><path d="m16 16 5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg>
              <input autoFocus value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Tafuta gari, dereva, simu au ukurasa..." aria-label="Tafuta gari, dereva, simu au ukurasa"/>
              <button type="button" onClick={() => setSearchOpen(false)} aria-label="Funga">Esc</button>
            </div>
            <div className="ux-search-meta">{query ? "Matokeo ya utafutaji" : "Vilivyotumika / kurasa"}</div>
            <div className="ux-search-results">
              {results.map((result) => (
                <button key={result.kind === "vehicle" ? "v-" + result.vehicle.id : "p-" + result.view} type="button" onClick={() => {
                  setSearchOpen(false);
                  if (result.kind === "vehicle") onOpenVehicle(result.vehicle);
                  else onNavigate(result.view);
                }}>
                  <span className="ux-result-icon">{result.kind === "vehicle" ? "🛺" : "▦"}</span>
                  <span><b>{result.label}</b><small>{result.hint}</small></span><i>↗</i>
                </button>
              ))}
              {results.length === 0 && <p className="ux-search-empty">Hakuna matokeo. Jaribu jina jingine.</p>}
            </div>
            <div className="ux-search-foot">Utafutaji wa magari, aina ya chombo, dereva, namba ya simu na kurasa. Tumia Ctrl/⌘ + K kufungua haraka.</div>
          </section>
        </div>
      )}
    </>
  );
}
