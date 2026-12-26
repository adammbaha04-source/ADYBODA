import { useEffect } from "react";
import "./landing-page.css";

type Props = { onLogin: () => void };

const features = [
  { number: "01", title: "Mapato na makusanyo", text: "Rekodi na fuatilia makusanyo ya kila siku ya vyombo vyako." },
  { number: "02", title: "Madeni na matumizi", text: "Pata picha iliyo wazi ya madeni, gharama na matumizi ya biashara." },
  { number: "03", title: "Magari na madereva", text: "Simamia taarifa za vyombo, madereva na mwenendo wa shughuli." },
  { number: "04", title: "Matengenezo na ripoti", text: "Fuatilia huduma za vyombo na tumia ripoti kuelewa biashara yako." },
];

export default function LandingPage({ onLogin }: Props) {
  useEffect(() => {
    document.title = "Usafiri360 | Usimamizi wa Biashara za Usafiri";
  }, []);

  return (
    <div className="u360-page">
      <header className="u360-header">
        <a className="u360-brand" href="# mwanzo" aria-label="Usafiri360 mwanzo">
          <span className="u360-brand-mark">U<span>360</span></span>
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
            <h1>Biashara yako ya usafiri, <em>kwa mtazamo mmoja.</em></h1>
            <p className="u360-lead">Usafiri360 ni mfumo wa kidijitali unaolenga kurahisisha usimamizi wa shughuli za biashara za usafiri — kuanzia makusanyo na matumizi hadi magari, madereva na matengenezo.</p>
            <div className="u360-actions">
              <button className="u360-primary" onClick={onLogin}>Ingia kwenye mfumo <span aria-hidden="true">→</span></button>
              <a className="u360-secondary" href="#huduma">Angalia vipengele <span aria-hidden="true">↓</span></a>
            </div>
            <p className="u360-micro">Kwa sasa uko katika hatua ya majaribio na maboresho.</p>
          </div>

          <div className="u360-visual" aria-label="Mchoro wa dhana ya usimamizi wa usafiri">
            <div className="u360-orbit u360-orbit-one" />
            <div className="u360-orbit u360-orbit-two" />
            <div className="u360-visual-center">
              <div className="u360-visual-logo">U<span>360</span></div>
              <strong>USAFIRI</strong>
              <small>USIMAMIZI WA BIASHARA</small>
            </div>
            <div className="u360-float u360-float-top"><span className="u360-float-icon">↗</span><span><b>Makusanyo</b><small>Ufuatiliaji wa mapato</small></span></div>
            <div className="u360-float u360-float-bottom"><span className="u360-float-icon">⌁</span><span><b>Magari na huduma</b><small>Taarifa sehemu moja</small></span></div>
            <div className="u360-visual-tag">TRANSPORT MANAGEMENT</div>
          </div>
        </section>

        <section className="u360-strip" aria-label="Aina za usafiri">
          <span>IMEJENGWA KWA MAHITAJI YA</span>
          <b>Bodaboda</b><i /> <b>Bajaji</b><i /> <b>Daladala</b><i /> <b>Hiace</b><i /> <b>Biashara nyingine za usafiri</b>
        </section>

        <section className="u360-features" id="huduma">
          <div className="u360-section-heading">
            <div><span className="u360-kicker">USIMAMIZI ULIOPANGWA</span><h2>Shughuli nyingi.<br /><em>Uelewa ulio wazi.</em></h2></div>
            <p>Lengo ni kukusaidia kuona kinachoendelea kwenye biashara yako bila kutegemea kumbukumbu zilizotawanyika sehemu tofauti.</p>
          </div>
          <div className="u360-feature-grid">
            {features.map((item) => (
              <article className="u360-feature" key={item.number}>
                <span className="u360-feature-number">{item.number}</span>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
                <span className="u360-feature-arrow" aria-hidden="true">↗</span>
              </article>
            ))}
          </div>
        </section>

        <section className="u360-about" id="kuhusu">
          <div className="u360-about-mark">360°</div>
          <div className="u360-about-copy">
            <span className="u360-kicker">KUHUSU USAFIRI360</span>
            <h2>Teknolojia inayokua pamoja na mahitaji ya usafiri.</h2>
            <p>Usafiri360 ni mradi unaoendelea kutengenezwa kwa lengo la kuwapa wamiliki na wasimamizi wa vyombo vya usafiri njia rahisi ya kupanga na kufuatilia shughuli zao za kila siku.</p>
            <p>Tunaboresha mfumo hatua kwa hatua na kujifunza kutokana na matumizi na maoni ya wanaojaribu.</p>
          </div>
        </section>

        <section className="u360-pilot">
          <div><span className="u360-kicker">HATUA YA SASA</span><h2>Mradi uko kwenye majaribio.</h2><p>Bado tunatengeneza na kuboresha mfumo. Taarifa za huduma na vipengele zinaweza kubadilika kadri mradi unavyoendelea.</p></div>
          <button className="u360-primary" onClick={onLogin}>Fungua mfumo <span aria-hidden="true">→</span></button>
        </section>
      </main>

      <footer className="u360-footer">
        <a className="u360-brand" href="#mwanzo"><span className="u360-brand-mark">U<span>360</span></span><span className="u360-brand-name">Usafiri<span>360</span></span></a>
        <p>Mradi wa teknolojia katika hatua ya majaribio na maboresho.</p>
        <span>© {new Date().getFullYear()} Usafiri360</span>
      </footer>
    </div>
  );
}
