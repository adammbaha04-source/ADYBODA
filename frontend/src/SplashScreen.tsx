import "./splash-screen.css";

export default function SplashScreen() {
  return (
    <main className="ady-splash" aria-label="AdyBajaji inafunguka">
      <div className="ady-splash-glow" />
      <div className="ady-splash-scene" aria-hidden="true">
        <div className="ady-splash-road"><span /></div>
        <svg className="ady-splash-bike" viewBox="0 0 520 250" role="img">
          <g className="ady-bike-motion" fill="none" strokeLinecap="round" strokeLinejoin="round">
            <path d="M24 164h68M8 184h54" stroke="#16b8b0" strokeWidth="5" opacity=".45" />
            <circle cx="150" cy="185" r="43" fill="#142c36" stroke="#102b35" strokeWidth="8" />
            <circle cx="150" cy="185" r="23" fill="#e8f6f5" stroke="#14aaa5" strokeWidth="7" />
            <circle cx="150" cy="185" r="6" fill="#102b35" />
            <circle cx="380" cy="185" r="43" fill="#142c36" stroke="#102b35" strokeWidth="8" />
            <circle cx="380" cy="185" r="23" fill="#e8f6f5" stroke="#14aaa5" strokeWidth="7" />
            <circle cx="380" cy="185" r="6" fill="#102b35" />
            <path d="M150 185l62-66 70 0 45 66h-95l-20-66M282 119l45-24 36 90M212 119l-17-28h-30" stroke="#0d3440" strokeWidth="13" />
            <path d="M202 115h91l29 44h-87z" fill="#13aaa5" stroke="#087f83" strokeWidth="7" />
            <path d="M292 117l31-23 32 0 22 21-10 15h-52z" fill="#0f777c" stroke="#0b4853" strokeWidth="6" />
            <path d="M332 94l-5-17 24-8 18 18-4 13" stroke="#102b35" strokeWidth="8" />
            <path d="M358 85l25 8" stroke="#102b35" strokeWidth="7" />
            <path d="M203 109l-17-37 22-33 31 8 19 42-21 31" fill="#0e777d" stroke="#102b35" strokeWidth="8" />
            <path d="M208 43l-8-17 20-16 29 12 8 27-15 16-26-6z" fill="#12aaa5" stroke="#102b35" strokeWidth="7" />
            <path d="M245 44l13 6-2 15-17 7" stroke="#102b35" strokeWidth="6" />
            <path d="M221 111l-24 26 20 18M253 113l29 8 22-19" stroke="#102b35" strokeWidth="11" />
            <path d="M193 145l-23 17 12 23M292 144l22 15" stroke="#102b35" strokeWidth="10" />
            <path d="M186 183h-19M399 183h-18" stroke="#102b35" strokeWidth="5" />
            <path d="M359 118l21 9 9 13" stroke="#f6b34b" strokeWidth="7" />
            <path d="M115 144l-19 0M105 158l-27 0" stroke="#13aaa5" strokeWidth="5" opacity=".55" />
          </g>
        </svg>
      </div>
      <div className="ady-splash-brand">
        <div className="ady-splash-mark">A</div>
        <div className="ady-splash-name">Ady<span>Bajaji</span></div>
        <p>SMART TRANSPORT MANAGEMENT</p>
      </div>
      <div className="ady-splash-loader" aria-hidden="true"><span /></div>
    </main>
  );
}
