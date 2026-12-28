import { useEffect, useState } from "react";

type Slide = { name: string; detail: string };

const slides: Slide[] = [
  { name: "Bajaji", detail: "Usimamizi wa bajaji zako" },
  { name: "Bodaboda", detail: "Fuatilia shughuli za bodaboda" },
  { name: "Daladala", detail: "Dhibiti mapato ya daladala" },
];

function BajajiArt() {
  return <svg viewBox="0 0 440 270" role="img" aria-label="Mchoro wa bajaji ya bluu" className="lg-vehicle-art">
    <ellipse cx="220" cy="244" rx="174" ry="13" fill="#071b1a" opacity=".22" />
    <circle cx="111" cy="210" r="35" fill="#111827" /><circle cx="111" cy="210" r="19" fill="#dbe4e8" /><circle cx="111" cy="210" r="8" fill="#64748b" />
    <circle cx="337" cy="210" r="39" fill="#111827" /><circle cx="337" cy="210" r="21" fill="#dbe4e8" /><circle cx="337" cy="210" r="9" fill="#64748b" />
    <path d="M50 192 60 119Q65 91 91 82L158 40Q177 25 212 25H300Q329 25 344 54L380 125 393 189Q397 204 379 211H72Q48 209 50 192Z" fill="#087ee8" stroke="#071d38" strokeWidth="8" strokeLinejoin="round" />
    <path d="M80 111 164 51Q179 40 209 40H294Q318 40 329 65L348 117Z" fill="#172536" stroke="#111827" strokeWidth="7" />
    <path d="M178 47 168 115H95L164 57Q169 51 178 47Z" fill="#9edaff" /><path d="M190 43H292Q311 43 319 63L340 116H180Z" fill="#9edaff" />
    <path d="M188 43 211 116" stroke="#e6f7ff" strokeWidth="8" opacity=".75" />
    <path d="M57 142H365L382 184H58Z" fill="#071827" />
    <rect x="71" y="149" width="58" height="36" rx="10" fill="#ffb21b" stroke="#fff1b9" strokeWidth="4" />
    <circle cx="287" cy="166" r="23" fill="#f8fafc" stroke="#1e293b" strokeWidth="7" /><circle cx="287" cy="166" r="8" fill="#93c5fd" />
    <path d="M130 121V194M153 121V194M161 121H245" stroke="#0b3c76" strokeWidth="8" />
    <path d="M76 197H377" stroke="#8de4ff" strokeWidth="5" />
    <path d="M90 79 158 38Q175 22 210 22H300Q331 22 348 55" fill="none" stroke="#111827" strokeWidth="13" strokeLinecap="round" />
    <path d="M207 22H300" stroke="#64748b" strokeWidth="5" />
  </svg>;
}

function BodabodaArt() {
  return <svg viewBox="0 0 440 270" role="img" aria-label="Mchoro wa bodaboda yenye dereva" className="lg-vehicle-art">
    <ellipse cx="218" cy="239" rx="160" ry="12" fill="#071b1a" opacity=".22" />
    <circle cx="105" cy="204" r="43" fill="#111827" /><circle cx="105" cy="204" r="25" fill="#dbe4e8" stroke="#64748b" strokeWidth="6" /><circle cx="105" cy="204" r="7" fill="#64748b" />
    <circle cx="333" cy="204" r="43" fill="#111827" /><circle cx="333" cy="204" r="25" fill="#dbe4e8" stroke="#64748b" strokeWidth="6" /><circle cx="333" cy="204" r="7" fill="#64748b" />
    <path d="M105 204 157 151 229 159 279 204M157 151 192 204 229 159 333 204M192 204H105" fill="none" stroke="#f59e0b" strokeWidth="12" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M156 150 188 126Q202 118 225 127L260 150 236 173H166Z" fill="#e11d48" stroke="#7f1d1d" strokeWidth="7" />
    <path d="M164 145H220" stroke="#fecdd3" strokeWidth="6" />
    <path d="M276 203 290 155 311 130" fill="none" stroke="#1e293b" strokeWidth="10" strokeLinecap="round" />
    <path d="M288 153 315 144 337 148" fill="none" stroke="#1e293b" strokeWidth="8" strokeLinecap="round" />
    <path d="M155 151 134 126 111 123" fill="none" stroke="#1e293b" strokeWidth="8" strokeLinecap="round" />
    <path d="M172 122 145 94 160 71 196 66 218 89 211 121Z" fill="#0f766e" stroke="#083344" strokeWidth="7" />
    <path d="M153 94Q152 55 190 48Q226 51 224 88L209 104H170Z" fill="#f8fafc" stroke="#0f172a" strokeWidth="7" />
    <path d="M162 81Q184 59 215 76" fill="none" stroke="#0ea5e9" strokeWidth="9" strokeLinecap="round" />
    <path d="M176 121 205 151 241 150" fill="none" stroke="#0f172a" strokeWidth="13" strokeLinecap="round" />
    <path d="M214 151 251 130 278 142" fill="none" stroke="#0f172a" strokeWidth="13" strokeLinecap="round" />
    <path d="M280 204 292 219" stroke="#475569" strokeWidth="7" />
  </svg>;
}

function DaladalaArt() {
  return <svg viewBox="0 0 440 270" role="img" aria-label="Mchoro wa daladala" className="lg-vehicle-art">
    <ellipse cx="222" cy="239" rx="181" ry="12" fill="#071b1a" opacity=".22" />
    <circle cx="119" cy="211" r="32" fill="#111827" /><circle cx="119" cy="211" r="17" fill="#dbe4e8" /><circle cx="119" cy="211" r="7" fill="#64748b" />
    <circle cx="343" cy="211" r="32" fill="#111827" /><circle cx="343" cy="211" r="17" fill="#dbe4e8" /><circle cx="343" cy="211" r="7" fill="#64748b" />
    <path d="M43 190V82Q43 59 67 56L321 42Q352 42 365 69L398 146V190Q398 204 382 207H58Q43 205 43 190Z" fill="#f8fafc" stroke="#0f172a" strokeWidth="8" strokeLinejoin="round" />
    <path d="M59 78 321 64Q340 64 349 84L371 137H59Z" fill="#075985" />
    <path d="M72 84 150 79V129H72Z" fill="#a5e5ff" /><path d="M160 78 235 73V129H160Z" fill="#a5e5ff" /><path d="M245 72 316 68Q331 68 338 88L355 129H245Z" fill="#a5e5ff" />
    <path d="M58 145H383V184H58Z" fill="#16a34a" />
    <path d="M64 145H379" stroke="#facc15" strokeWidth="8" />
    <rect x="75" y="153" width="58" height="27" rx="5" fill="#e2e8f0" /><rect x="146" y="153" width="58" height="27" rx="5" fill="#e2e8f0" /><rect x="218" y="153" width="58" height="27" rx="5" fill="#e2e8f0" />
    <path d="M285 145V184" stroke="#0f172a" strokeWidth="5" /><path d="M301 150H367V184H301Z" fill="#dbeafe" />
    <rect x="304" y="51" width="48" height="19" rx="5" fill="#facc15" stroke="#0f172a" strokeWidth="3" /><path d="M310 60H345" stroke="#0f172a" strokeWidth="4" />
    <path d="M44 190H396" stroke="#0f172a" strokeWidth="7" />
  </svg>;
}

const artwork = [<BajajiArt key="bajaji" />, <BodabodaArt key="bodaboda" />, <DaladalaArt key="daladala" />];

export default function LoginTransportSlider() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const timer = window.setInterval(() => setActive((current) => (current + 1) % slides.length), 4800);
    return () => window.clearInterval(timer);
  }, [paused]);

  const go = (direction: number) => setActive((current) => (current + direction + slides.length) % slides.length);

  return <section className="lg-showcase" aria-label="Aina za vyombo vinavyosimamiwa na U360" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
    <div className="lg-showcase-top">
      <img src="/usafiri360-logo.svg" alt="U360 — Usafiri wako, mapato yako" className="lg-showcase-logo" />
      <span className="lg-showcase-pill"><i /> Mfumo wa usimamizi wa usafiri</span>
    </div>
    <div className="lg-slider-window">
      <div className="lg-slider-track" style={{ transform: `translateX(-${active * 100}%)` }}>
        {slides.map((slide, index) => <div className="lg-transport-slide" key={slide.name} aria-hidden={active !== index}>
          <div className={`lg-vehicle-stage lg-vehicle-${index}`}>{artwork[index]}</div>
        </div>)}
      </div>
      <button type="button" className="lg-slider-arrow lg-slider-prev" onClick={() => go(-1)} aria-label="Usafiri uliotangulia">‹</button>
      <button type="button" className="lg-slider-arrow lg-slider-next" onClick={() => go(1)} aria-label="Usafiri unaofuata">›</button>
    </div>
    <div className="lg-showcase-caption" aria-live="polite">
      <strong>{slides[active].name}</strong>
      <span>{slides[active].detail}</span>
    </div>
    <div className="lg-slider-dots" aria-label="Chagua aina ya usafiri">
      {slides.map((slide, index) => <button type="button" key={slide.name} onClick={() => setActive(index)} className={active === index ? "active" : ""} aria-label={`Onyesha ${slide.name}`} aria-pressed={active === index} />)}
    </div>
  </section>;
}
