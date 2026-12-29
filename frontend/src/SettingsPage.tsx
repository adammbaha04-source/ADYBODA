import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { getMe, patchMe, listDeviceSessions, revokeDeviceSession, logoutAllDevices, type MeProfile, type DeviceSessionInfo, clearToken } from "./api";
import { BACKGROUND_LABELS, PALETTES, applyAppearance, fileToAvatar } from "./theme";

const ACCENTS = ["#f97316", "#6366f1", "#0ea5e9", "#10b981", "#ec4899", "#8b5cf6", "#eab308"];

export default function SettingsPage({ onLogout }: { onLogout: () => void }) {
  const [me, setMe] = useState<MeProfile | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [devices, setDevices] = useState<DeviceSessionInfo[]>([]);
  const [devicesLoading, setDevicesLoading] = useState(true);
  const [deviceBusy, setDeviceBusy] = useState(false);
  const [brandName, setBrandName] = useState("");
  const logoRef = useRef<HTMLInputElement>(null);
  const [brandBusy, setBrandBusy] = useState(false);

  useEffect(() => {
    getMe().then((p) => { setMe(p); setBrandName(p.business_name || ""); }).catch((e: Error) => setError(e.message));
    listDeviceSessions().then(setDevices).catch((e: Error) => setError(e.message)).finally(() => setDevicesLoading(false));
  }, []);

  async function change(data: Partial<Pick<MeProfile, "theme" | "background" | "accent">>) {
    if (!me) return;
    const optimistic = { ...me, ...data };
    setMe(optimistic);
    applyAppearance(optimistic);             // show the change at once
    try {
      const saved = await patchMe(data);
      setMe(saved); applyAppearance(saved);
      setNotice("Mipangilio imehifadhiwa.");
    } catch (err) { setError((err as Error).message); }
  }

  async function saveBrand(data: { business_name?: string; business_logo?: string }) {
    setBrandBusy(true);
    try {
      const saved = await patchMe(data);
      setMe(saved);
      setBrandName(saved.business_name || "");
      setNotice("Utambulisho wa biashara umehifadhiwa.");
    } catch (e) { setError((e as Error).message); }
    finally { setBrandBusy(false); }
  }
  async function chooseLogo(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    try { await saveBrand({ business_logo: await fileToAvatar(f) }); }
    catch (err) { setError((err as Error).message); }
  }
  if (!me) return <p className="hint">{error || "Inapakia..."}</p>;

  return (
    <>
      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}

      {me.role === "owner" && <section className="card">
        <h3>Utambulisho wa biashara</h3>
        <p className="hint">Jina na logo hizi zitaonekana kwenye mfumo na ripoti zako.</p>
        <label className="switch-row"><span><b>Jina la biashara</b></span>
          <input value={brandName} maxLength={120} onChange={(e) => setBrandName(e.target.value)} placeholder="Jina la kampuni au lako" />
        </label>
        <button type="button" disabled={brandBusy || !brandName.trim()} onClick={() => saveBrand({ business_name: brandName.trim() })}>Hifadhi jina</button>
        <div className="switch-row" style={{ alignItems: "center", gap: 12 }}>
          {me.business_logo ? <img src={me.business_logo} alt="Logo ya biashara" style={{ width: 76, height: 64, objectFit: "contain" }} /> : <span className="hint">Bado hakuna logo</span>}
          <button type="button" disabled={brandBusy} onClick={() => logoRef.current?.click()}>Pakia / Badili logo</button>
          {me.business_logo && <button type="button" disabled={brandBusy} onClick={() => saveBrand({ business_logo: "" })}>Ondoa</button>}
          <input ref={logoRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={chooseLogo} hidden />
        </div>
      </section>}
      <section className="card">
        <h3>Vifaa vilivyoingia</h3>
        <p className="hint">Dhibiti vifaa vinavyotumia akaunti hii. Kutoa kifaa kimoja hakuathiri vingine.</p>
        {devicesLoading ? <p className="hint">Inapakia vifaa...</p> : devices.length === 0 ? <p className="hint">Hakuna session nyingine iliyoorodheshwa.</p> : devices.map((device) => (
          <div key={device.id} className="switch-row" style={{ gap: 12, alignItems: "center" }}>
            <span>
              <b>{device.device_name || "Kifaa"}</b>{device.current ? " (Kifaa hiki)" : ""}
              <br /><small className="hint">Mara ya mwisho: {new Date(device.last_seen_at).toLocaleString()}</small>
            </span>
            <button type="button" disabled={deviceBusy || device.current} onClick={async () => {
              if (!confirm("Unataka kutoa kifaa hiki kwenye akaunti?")) return;
              setDeviceBusy(true);
              try { await revokeDeviceSession(device.id); setDevices((rows) => rows.filter((x) => x.id !== device.id)); setNotice("Kifaa kimetolewa."); }
              catch (e) { setError((e as Error).message); }
              finally { setDeviceBusy(false); }
            }}>Ondoa</button>
          </div>
        ))}
        <button type="button" className="logout-btn" disabled={deviceBusy} onClick={async () => {
          if (!confirm("Hii itatoa vifaa VYOTE, pamoja na hiki unachotumia sasa. Unaendelea?")) return;
          setDeviceBusy(true);
          try { await logoutAllDevices(); clearToken(); onLogout(); }
          catch (e) { setError((e as Error).message); }
          finally { setDeviceBusy(false); }
        }}>Toka kwenye vifaa vyote</button>
      </section>

      <section className="card">
        <h3>Muonekano</h3>
        <label className="switch-row">
          <span><b>Dark mode</b><br /><small className="hint">Badilisha kati ya mwanga na giza.</small></span>
          <input type="checkbox" checked={me.theme === "dark"} onChange={(e) => change({ theme: e.target.checked ? "dark" : "light" })} />
        </label>
      </section>

      <section className="card">
        <h3>Background</h3>
        <div className="bg-grid">
          {Object.keys(PALETTES).map((k) => {
            const [a, b, c] = PALETTES[k];
            return (
              <button key={k} className={"bg-card" + (me.background === k ? " on" : "")} onClick={() => change({ background: k })}>
                <div className="bg-swatch" style={{ background: `linear-gradient(135deg, ${a}, ${b}, ${c})` }} />
                <span>{BACKGROUND_LABELS[k]}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="card">
        <h3>Rangi ya msisitizo</h3>
        <div className="swatch-row">
          {ACCENTS.map((c) => (
            <button key={c} className={"swatch" + (me.accent === c ? " on" : "")} style={{ background: c }}
              aria-label={`Rangi ${c}`} onClick={() => change({ accent: c })} />
          ))}
        </div>
        <label className="color-pick">Chagua rangi yako
          <input type="color" value={me.accent} onChange={(e) => change({ accent: e.target.value })} />
        </label>
      </section>
    </>
  );
}
