import { useCallback, useEffect, useRef, useState } from "react";
import Dashboard from "./Dashboard";
import LandingPage from "./LandingPage";
import Login from "./Login";
import SplashScreen from "./SplashScreen";
import { clearToken, getMe, getToken, getRefreshToken, upgradeLegacySession, logoutCurrentDevice } from "./api";

// Muda wa kutoka yenyewe bila kutumia app (dakika 5)
const IDLE_MS = 5 * 60 * 1000;
const KEY = "adybajaj_last_active";

function readLast(): number {
  try { return Number(localStorage.getItem(KEY)) || 0; } catch { return 0; }
}
function writeLast(t: number) {
  try { localStorage.setItem(KEY, String(t)); } catch { /* ignore */ }
}
function expired(): boolean {
  const last = readLast();
  return last > 0 && Date.now() - last > IDLE_MS;
}

export default function App() {
  const [showSplash, setShowSplash] = useState(true);
  const [showLogin, setShowLogin] = useState(false);
  const [loggedIn, setLoggedIn] = useState(() => {
    if (getToken() === null) return false;
    if (expired()) { clearToken(); return false; }
    return true;
  });
  const lastWrite = useRef(0);
  const [onboardingRequired, setOnboardingRequired] = useState<boolean | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setShowSplash(false), 3000);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!loggedIn) { setOnboardingRequired(false); return; }
    let active = true;
    getMe().then(async (profile) => {
      if (!getRefreshToken()) {
        try { await upgradeLegacySession(); } catch { /* offline/legacy transition: keep the current session */ }
      }
      if (active) setOnboardingRequired(profile.role === "owner" && profile.onboarding_complete === false);
    }).catch(() => { if (active) setOnboardingRequired(false); });
    return () => { active = false; };
  }, [loggedIn]);

  const logout = useCallback(() => {
    if (getToken()) void logoutCurrentDevice().catch(() => clearToken());
    else clearToken();
    setLoggedIn(false);
    setShowLogin(false);
  }, []);

  useEffect(() => {
    if (!loggedIn) return;
    const now = Date.now();
    lastWrite.current = now;
    writeLast(now);

    const check = () => { if (expired()) logout(); };
    const touch = () => {
      const t = Date.now();
      if (t - lastWrite.current < 2000) return;
      if (expired()) { logout(); return; }
      lastWrite.current = t;
      writeLast(t);
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") check();
    };

    const events = ["click", "keydown", "touchstart", "scroll", "mousemove"];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("pageshow", check);
    window.addEventListener("focus", check);
    const timer = window.setInterval(check, 30000);

    return () => {
      events.forEach((e) => window.removeEventListener(e, touch));
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("pageshow", check);
      window.removeEventListener("focus", check);
      window.clearInterval(timer);
    };
  }, [loggedIn, logout]);

  if (showSplash) return <SplashScreen />;
  if (!loggedIn) {
    return showLogin
      ? <div className="u360-login-screen"><button className="u360-back-home" onClick={() => setShowLogin(false)}>← Rudi kwenye ukurasa wa mwanzo</button><Login onDone={() => setLoggedIn(true)} /></div>
      : <LandingPage onLogin={() => setShowLogin(true)} />;
  }
  if (onboardingRequired === null) return <div className="app-loading">Inapakia akaunti...</div>;
  if (onboardingRequired) return <Login initialStep="setup" onDone={() => setOnboardingRequired(false)} />;
  return <Dashboard onLogout={logout} />;
}
