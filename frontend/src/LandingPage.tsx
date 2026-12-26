import { useEffect } from "react";
import "./landing-page.css";

type Props = { onLogin: () => void };

const features = [
  { number: "01", icon: "↗", title: "Mapato na makusanyo", text: "Rekodi na fuatilia makusanyo ya kila siku ya vyombo vyako." },
  { number: "02", icon: "◈", title: "Madeni na matumizi", text: "Pata picha iliyo wazi ya madeni, gharama na matumizi ya biashara." },
  { number: "03", icon: "▤", title: "Magari na madereva", text: "Simamia taarifa za vyombo, madereva na mwenendo wa shughuli." },
  { number: "04", icon: "◷", title: "Matengenezo na ripoti", text: "Fuatilia huduma za vyombo na tumia ripoti kuelewa biashara yako." },
];

export default function LandingPage({ onLogin }: Props) {
  useEffect(() => {
    document.title = "Usafiri360 | Usimamizi wa Biashara za Usafiri";
  }, []);

  return (
    <div className="u360-page">
      <header className="u360-header">
        <a className="u360-brand" href="#mwanzo" aria-label="Usafiri360 mwanzo">
          <span className="u360-brand-mark"><span className="u360-mark-u">U</span><span className="u360-mark-360">360</span></span>
          <span className="u360-brand-name">Usafiri<span>360</span></span>
        </a>
        <nav className="u360-nav" aria-label="Urambazaji mkuu">
          <a href="#huduma">Vipengele</a>
          <a href="#kuhusu">Kuhusu mradi</a>
        </nav>
        <button className="u360-login u360-login-top" onClick={onLogin}>Ingia kwenye mfumo <span aria-hidden="true">↗</span></button>
      </header>

      <main>
        <section className="u360-hero" id="mwanzo">
          <div className="u360-hero-copy">
            <div className="u360-eyebrow"><span className="u360-live-dot" /> MRADI WA TEKNOLOJIA KATIKA MAJARIBIO</div>
            <h1>Simamia usafiri wako.<br /><em>Elewa biashara yako.</em></h1>
            <p className="u360-lead">Usafiri360 inakupa njia rahisi ya kufuatilia makusanyo, matumizi, madeni, vyombo na shughuli za biashara yako ya usafiri — sehemu moja.</p>
            <div className="u360-actions">
              <button className="u360-primary" onClick={onLogin}>Ingia kwenye mfumo <span aria-hidden="true">→</span></button>
              <a className="u360-secondary" href="#huduma">Gundua mfumo <span aria-hidden="true">↓</span></a>
            </div>
            <div className="u360-trust-note"><span className="u360-check">✓</span><span>Kwa wamiliki na wasimamizi wa biashara za usafiri</span></div>
            <p className="u360-micro">Kwa sasa mradi uko katika hatua ya majaribio na maboresho.</p>
          </div>

          <div className="u360-visual" aria-label="Muonekano wa mfano wa dashibodi ya Usafiri360">
            <div className="u360-visual-glow" />
            <div className="u360-orbit u360-orbit-one" />
            <div className="u360-orbit u360-orbit-two" />
            <div className="u360-dashboard-preview">
              <div className="u360-preview-top">
                <div className="u360-preview-brand"><span>U</span> Usafiri< b>360</b></div>
                <div className="u360-preview-avatar">A</div>
              </div>
              <div className="u360-preview-welcome"><div><small>MUHTASARI WA BIASHARA</small><strong>Karibu tena 👋</strong></div><span className="u360-preview-period">Wiki hii⌄</span></div>
              <div className="u360-preview-stats">
                <div className="u360-preview-stat"><small>MAKUSANYO</small><strong>TSh 840,000</strong><span className="u360-positive">↗ Muhtasari wa mapato</span></div>
                <div className="u360-preview-stat"><small>VYOMBO</small><strong>08</strong><span>Vinavyosimamiwa</span></div>
              </div>
              <div className="u360-preview-chart-head"><strong>Mwenendo wa makusanyo</strong><span> siku 7</span></div>
              <div className="u360-chart">
                {[34, 52, 43, 72, 58, 88, 68].map((height, index) => <span className={index === 5 ? "is-highlight" : ""} style={{ height: height + "%" }} key={index} />)}
              </div>
              <div className="u360-preview-foot"><span><i className="u360-dot-teal" /> Makusanyo</span><span>Muonekano wa mfano</span></div>
            </div>
            <div className="u360-float u360-float-top"><span className="u360-float-icon">↗</span><span><b>Ufuatiliaji rahisi</b><small>Biashara sehemu moja</small></span></div>
            <div className="u360-float u360-float-bottom"><span className="u360-float-icon">✓</span><span><b>Udhibiti wa shughuli</b><small>Taarifa zilizo pangwa</small></span></div>
            <div className="u360-visual-tag">USAFIRI360 • TRANSPORT MANAGEMENT</div>
          </div>
        </section>

        <section className="u360-strip" aria-label="Aina za usafiri">
          <span>IMEJENGWA KWA MAHITAJI YA</span>
          <b>Bodaboda</b><i /> <b>Bajaji</b><i /> <b>Daladala</b><i /> <b>Hiace</b><i /> <b>Biashara nyingine za usafiri</b>
        </section>

        <section className="u360-features" id="huduma">
          <div className="u360-section-heading">
            <div><span className="u360-kicker">KILA KITU KWA MPANGILIO</span><h2>Usimamizi bora huanza<br /><em>na taarifa zilizo wazi.</em></h2></div>
            <p>Badala ya kutegemea kumbukumbu zilizotawanyika, lenga kuwa na picha moja ya shughuli muhimu za biashara yako.</p>
          </div>
          <div className="u360-feature-grid">
            {features.map((item) => (
              <article className="u360-feature" key={item.number}>
                <div className="u360-feature-top"><span className="u360-feature-icon">{item.icon}</span><span className="u360-feature-number">{item.number}</span></div>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
                <span className="u360-feature-arrow" aria-hidden="true">↗</span>
              </article>
            ))}
          </div>
        </section>

        <section className="u360-about" id="kuhusu">
          <div className="u360-about-art"><div className="u360-about-ring">360<span>°</span></div><div className="u360-about-orbit-dot" /></div>
          <div className="u360-about-copy">
            <span className="u360-kicker">KUHUSU USAFIRI360</span>
            <h2>Teknolojia inayokua pamoja na mahitaji ya usafiri.</h2>
            <p>Usafiri360 ni mradi wa teknolojia unaoendelea kutengenezwa kwa lengo la kuwapa wamiliki na wasimamizi wa vyombo vya usafiri njia rahisi ya kupanga na kufuatilia shughuli zao za kila siku.</p>
            <p>Tunaboresha mfumo hatua kwa hatua na kujifunza kutokana na matumizi na maoni ya wanaojaribu.</p>
          </div>
        </section>

        <section className="u360-pilot">
          <div className="u360-pilot-symbol">U<span>360</span></div>
          <div className="u360-pilot-copy"><span className="u360-kicker">HATUA YA SASA</span><h2>Safari ya maboresho inaendelea.</h2><p>Mradi uko kwenye majaribio. Tunakaribisha matumizi na maoni yatakayosaidia kuuboresha mfumo.</p></div>
          <button className="u360-primary" onClick={onLogin}>Fungua mfumo <span aria-hidden="true">→</span></button>
        </section>
      </main>

      <footer className="u360-footer">
        <a className="u360-brand" href="#mwanzo"><span className="u360-brand-mark"><span className="u360-mark-u">U</span><span className="u360-mark-360">360</span></span><span className="u360-brand-name">Usafiri<span>360</span></span></a>
        <p>Mradi wa teknolojia katika hatua ya majaribio na maboresho.</p>
        <span>© {new Date().getFullYear()} Usafiri360</span>
      </footer>
    </div>
  );
}
