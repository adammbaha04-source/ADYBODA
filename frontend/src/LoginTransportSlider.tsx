import { useEffect, useState } from "react";

type Slide = { name: string; detail: string; image: string; alt: string };

const slides: Slide[] = [
  { name: "Bajaji", detail: "Usimamizi wa bajaji zako", image: "/images/u360-bajaji.webp", alt: "Bajaji ya bluu" },
  { name: "Bodaboda", detail: "Fuatilia shughuli za bodaboda", image: "/images/u360-bodaboda.webp", alt: "Dereva wa bodaboda akiwa na abiria" },
  { name: "Daladala", detail: "Dhibiti mapato ya daladala", image: "/images/u360-daladala.webp", alt: "Daladala ya bluu na nyeupe" },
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

  return <section className="lg-showcase" aria-label="Aina za vyombo vinavyosimamiwa na U360" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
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
