import { useEffect, useState } from "react";

type Slide = { name: string; detail: string; image: string; alt: string };

const slides: Slide[] = [
  { name: "Huduma za Usafiri360", detail: "Simamia huduma zako za usafiri sehemu moja", image: "/U360-hufuma.png", alt: "Huduma za Usafiri360" },
  { name: "Mapato", detail: "Fuatilia mapato ya biashara yako kwa urahisi", image: "/U360-mapato.png", alt: "Usimamizi wa mapato wa Usafiri360" },
  { name: "Ripoti", detail: "Pata picha halisi ya mwenendo wa biashara yako", image: "/U360-repoti.png", alt: "Ripoti za biashara za Usafiri360" },
  { name: "Service", detail: "Panga na fuatilia matengenezo ya vyombo vyako", image: "/U360-service.png", alt: "Usimamizi wa service wa Usafiri360" },
];

export default function LoginTransportSlider() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const timer = window.setInterval(() => setActive((current) => (current + 1) % slides.length), 4800);
    return () => window.clearInterval(timer);
  }, [paused]);

  const go = (direction: number) => setActive((current) => (current + direction + slides.length) % slides.length);

  return <section className="lg-showcase" aria-label="Vipengele vya Usafiri360" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
    <div className="lg-showcase-top">
      <img src="/usafiri360-logo.svg" alt="U360 — Usafiri wako, mapato yako" className="lg-showcase-logo" />
      <span className="lg-showcase-pill"><i /> Mfumo wa usimamizi wa usafiri</span>
    </div>
    <div className="lg-slider-window">
      <img className="lg-showcase-watermark" src="/usafiri360-logo.svg" alt="" aria-hidden="true" />
      <div className="lg-slider-track" style={{ transform: `translateX(-${active * 100}%)` }}>
        {slides.map((slide, index) => <div className="lg-transport-slide" key={slide.name} aria-hidden={active !== index}>
          <div className={`lg-vehicle-stage lg-vehicle-${index}`}>
            <img className="lg-vehicle-photo" src={slide.image} alt={slide.alt} draggable={false} />
          </div>
        </div>)}
      </div>
      <button type="button" className="lg-slider-arrow lg-slider-prev" onClick={() => go(-1)} aria-label="Picha iliyotangulia">‹</button>
      <button type="button" className="lg-slider-arrow lg-slider-next" onClick={() => go(1)} aria-label="Picha inayofuata">›</button>
    </div>
    <div className="lg-showcase-caption" aria-live="polite">
      <strong>{slides[active].name}</strong>
      <span>{slides[active].detail}</span>
    </div>
    <div className="lg-slider-dots" aria-label="Chagua kipengele">
      {slides.map((slide, index) => <button type="button" key={slide.name} onClick={() => setActive(index)} className={active === index ? "active" : ""} aria-label={`Onyesha ${slide.name}`} aria-pressed={active === index} />)}
    </div>
  </section>;
}
