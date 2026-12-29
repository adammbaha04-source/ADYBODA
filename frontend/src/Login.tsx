import { useState, type FormEvent, type ReactNode } from "react";
import { ApiError, isNetworkError, login, loginWithGoogle, registerOwner, completeBusinessSetup } from "./api";
import GoogleSignInButton from "./GoogleSignInButton";
import LoginTransportSlider from "./LoginTransportSlider";
import { fileToAvatar } from "./theme";
import "./login.css";

function Icon({ children }: { children: ReactNode }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true">{children}</svg>;
}
const UserIcon = () => (<Icon><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></Icon>);
const LockIcon = () => (<Icon><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></Icon>);
const EyeIcon = () => (<Icon><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></Icon>);
const EyeOffIcon = () => (<Icon><path d="M3 3l18 18" /><path d="M10.6 10.6a2 2 0 0 0 2.8 2.8" /><path d="M9.9 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.2M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7a9.7 9.7 0 0 0 4.1-.9" /></Icon>);
const ArrowRight = () => (<Icon><path d="M5 12h14M13 6l6 6-6 6" /></Icon>);
const TabUsers = () => (<Icon><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c0-3.6 2.9-5.5 6.5-5.5s6.5 1.9 6.5 5.5" /><circle cx="17" cy="9" r="2.8" /><path d="M16 14.2c3.2 0 5.5 1.6 5.5 4.8" /></Icon>);
const TabChart = () => (<Icon><path d="M4 20V11M10 20V4M16 20v-7M22 20H2" /></Icon>);
const PersonIcon = () => (<Icon><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></Icon>);

function PasswordInput({ label, value, onChange, autoComplete, minLength }: { label: string; value: string; onChange: (v: string) => void; autoComplete: string; minLength?: number; }) {
  const [show, setShow] = useState(false);
  return (
    <label className="lg-field"><span className="lg-input"><LockIcon />
      <input type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={label} aria-label={label} autoComplete={autoComplete} minLength={minLength} required />
      <button type="button" className="lg-eye" aria-label={show ? "Ficha nenosiri" : "Onyesha nenosiri"} onClick={() => setShow((s) => !s)}>{show ? <EyeOffIcon /> : <EyeIcon />}</button>
    </span></label>
  );
}
function isStrongPassword(value: string): boolean { return value.length >= 8 && /[A-Z]/.test(value) && /[a-z]/.test(value) && /[0-9]/.test(value) && /[^A-Za-z0-9]/.test(value); }
function loginErrorMessage(err: unknown): string {
  if (isNetworkError(err)) return (err as Error).message;
  if (err instanceof ApiError && err.status >= 500) return "Seva haipatikani kwa sasa. Jaribu tena baadaye.";
  return err instanceof Error ? err.message : "Email au nenosiri si sahihi.";
}

export default function Login({ onDone, initialStep = "auth" }: { onDone: () => void; initialStep?: "auth" | "setup" }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [step, setStep] = useState<"auth" | "setup">(initialStep);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [business, setBusiness] = useState("");
  const [businessLogo, setBusinessLogo] = useState("");
  const [phone, setPhone] = useState("");
  const [rUsername, setRUsername] = useState("");
  const [rPassword, setRPassword] = useState("");
  const [rConfirm, setRConfirm] = useState("");

  function switchMode(m: "login" | "register") { setMode(m); setError(""); }
  async function doLogin(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try { await login(username.trim(), password); onDone(); }
    catch (err) { setError(loginErrorMessage(err)); }
    finally { setBusy(false); }
  }
  async function handleGoogle(idToken: string) {
    setBusy(true); setError("");
    try {
      const needsSetup = await loginWithGoogle(idToken);
      if (needsSetup) setStep("setup");
      else onDone();
    } catch (err) { setError(loginErrorMessage(err) || "Kuingia kwa Google kumeshindikana."); }
    finally { setBusy(false); }
  }
  async function doRegister(e: FormEvent) {
    e.preventDefault();
    if (!isStrongPassword(rPassword)) { setError("Password dhaifu. Tumia angalau herufi 8, herufi kubwa na ndogo, namba na alama maalumu."); return; }
    if (rPassword !== rConfirm) { setError("Password na Confirm Password hazifanani."); return; }
    setBusy(true); setError("");
    try {
      await registerOwner({ full_name: fullName.trim(), business_name: business.trim(), phone: phone.trim(), username: rUsername.trim(), password: rPassword, business_logo: businessLogo });
      onDone();
    } catch (err) { setError(loginErrorMessage(err) || "Usajili haukukamilika."); }
    finally { setBusy(false); }
  }
  async function doBusinessSetup(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try {
      await completeBusinessSetup({ business_name: business.trim(), phone: phone.trim(), business_logo: businessLogo });
      onDone();
    } catch (err) { setError(loginErrorMessage(err) || "Taarifa za biashara hazijahifadhiwa."); }
    finally { setBusy(false); }
  }

  return (
    <div className="lg-page">
      <LoginTransportSlider />
      <main className="lg-card">
        <span className="lg-avatar" aria-hidden="true"><PersonIcon /></span>
        {step === "setup" ? (
          <>
            <h2 className="lg-title">Taarifa za biashara</h2>
            <p className="lg-sub">Akaunti yako imefunguliwa. Kamilisha taarifa hizi ili kuanza kutumia Usafiri360.</p>
            <form onSubmit={doBusinessSetup} className="lg-form">
              <p className="lg-note">Hatua hii ni tofauti na kufungua akaunti. Taarifa zako zitahifadhiwa kwenye wasifu wa biashara yako.</p>
              <label className="lg-field"><span className="lg-input"><UserIcon /><input value={business} onChange={(e) => setBusiness(e.target.value)} placeholder="Jina la biashara" aria-label="Jina la biashara" autoComplete="organization" required /></span></label>
              <label className="lg-field"><span className="lg-input"><input type="file" accept="image/png,image/jpeg,image/webp,image/gif" aria-label="Logo ya biashara (hiari)" onChange={async (e) => { const f=e.target.files?.[0]; e.target.value=""; if(f){ try { setBusinessLogo(await fileToAvatar(f)); } catch(err){ setError((err as Error).message); } } }} /></span></label>
              {businessLogo && <img src={businessLogo} alt="Logo ya biashara" style={{maxWidth:88,maxHeight:64,objectFit:"contain"}} />}

              <label className="lg-field"><span className="lg-input"><input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Namba ya simu ya biashara" aria-label="Namba ya simu ya biashara" inputMode="tel" autoComplete="tel" required /></span></label>
              {error && <p className="lg-error" role="alert">{error}</p>}
              <button type="submit" className="lg-submit" disabled={busy}><span>{busy ? "Inahifadhi..." : "Hifadhi na Endelea"}</span>{!busy && <ArrowRight />}</button>
            </form>
          </>
        ) : (
          <>
            <h2 className="lg-title">{mode === "login" ? "Karibu U360" : "Fungua akaunti"}</h2>
            <p className="lg-sub">{mode === "login" ? "Ingia kwenye akaunti yako ili kuendelea" : "Unda akaunti yako kwanza. Taarifa za biashara utajaza hatua inayofuata."}</p>
            <div className="lg-tabs" role="tablist">
              <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "on" : ""} onClick={() => switchMode("login")}><TabUsers /><span>Ingia</span></button>
              <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "on" : ""} onClick={() => switchMode("register")}><TabChart /><span>Jisajili</span></button>
            </div>
            {mode === "login" ? (
              <form onSubmit={doLogin} className="lg-form">
                <label className="lg-field"><span className="lg-input"><UserIcon /><input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username (au email kwa akaunti za zamani)" aria-label="Username" autoComplete="username" autoCapitalize="none" required /></span></label>
                <PasswordInput label="Nenosiri" value={password} onChange={setPassword} autoComplete="current-password" />
                {error && <p className="lg-error" role="alert">{error}</p>}
                <button type="submit" className="lg-submit" disabled={busy}><span>{busy ? "Inaingia..." : "Ingia"}</span>{!busy && <ArrowRight />}</button>
                <p className="lg-switch">Huna akaunti? <button type="button" className="lg-link" onClick={() => switchMode("register")}>Jisajili sasa</button></p>
              </form>
            ) : (
              <form onSubmit={doRegister} className="lg-form">
                <label className="lg-field"><span className="lg-input"><UserIcon /><input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Jina kamili" aria-label="Jina kamili" autoComplete="name" required /></span></label>
                <label className="lg-field"><span className="lg-input"><UserIcon /><input value={business} onChange={(e) => setBusiness(e.target.value)} placeholder="Jina la kampuni" aria-label="Jina la kampuni" autoComplete="organization" required /></span></label>
                <label className="lg-field"><span className="lg-input"><input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Namba ya simu" aria-label="Namba ya simu" inputMode="tel" autoComplete="tel" maxLength={20} required /></span></label>
                <label className="lg-field"><span className="lg-input"><UserIcon /><input value={rUsername} onChange={(e) => setRUsername(e.target.value)} placeholder="Username (mfano: adam2026)" aria-label="Username" autoComplete="username" autoCapitalize="none" minLength={3} maxLength={30} required /></span></label>
                <PasswordInput label="Password (angalau herufi 8)" value={rPassword} onChange={setRPassword} autoComplete="new-password" minLength={8} />
                <div className="lg-password-rules" aria-live="polite">
                  <span className={rPassword.length >= 8 ? "ok" : ""}>✓ Herufi 8 au zaidi</span>
                  <span className={/[A-Z]/.test(rPassword) ? "ok" : ""}>✓ Herufi kubwa (A–Z)</span>
                  <span className={/[a-z]/.test(rPassword) ? "ok" : ""}>✓ Herufi ndogo (a–z)</span>
                  <span className={/[0-9]/.test(rPassword) ? "ok" : ""}>✓ Namba (0–9)</span>
                  <span className={/[^A-Za-z0-9]/.test(rPassword) ? "ok" : ""}>✓ Alama maalumu (!@#$)</span>
                </div>
                <PasswordInput label="Confirm Password" value={rConfirm} onChange={setRConfirm} autoComplete="new-password" minLength={8} />
                {error && <p className="lg-error" role="alert">{error}</p>}
                <button type="submit" className="lg-submit" disabled={busy}><span>{busy ? "Inajisajili..." : "Jisajili"}</span>{!busy && <ArrowRight />}</button>
                <p className="lg-switch">Una akaunti? <button type="button" className="lg-link" onClick={() => switchMode("login")}>Ingia hapa</button></p>
              </form>
            )}
            <div className="lg-or"><span>AU ENDELEA KWA GOOGLE</span></div>
            <GoogleSignInButton onCredential={handleGoogle} />
            {busy && <p className="lg-note" role="status">Tafadhali subiri...</p>}
          </>
        )}
      </main>
    </div>
  );
}
