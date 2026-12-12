import "./splash-screen.css";

export default function SplashScreen() {
  return (
    <main className="ady-splash" aria-label="AdyBajaji inafunguka">
      <div className="ady-splash-orbit" aria-hidden="true" />
      <div className="ady-splash-scene">
        <img
          className="ady-splash-bike"
          src="/adyboda-passenger.gif"
          alt="Boda yenye dereva na abiria ikiingia kwa mwendo"
          fetchPriority="high"
        />
      </div>
      <div className="ady-splash-brand">
        <div className="ady-splash-name">Ady<span>Bajaji</span></div>
        <p>SMART TRANSPORT MANAGEMENT</p>
      </div>
      <div className="ady-splash-loader" aria-hidden="true"><span /></div>
    </main>
  );
}
