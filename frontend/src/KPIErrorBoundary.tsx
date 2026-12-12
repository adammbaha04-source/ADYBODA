import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { failed: boolean; message: string };

export default class KPIErrorBoundary extends Component<Props, State> {
  state: State = { failed: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { failed: true, message: error?.message || "Hitilafu isiyojulikana wakati wa kuonyesha KPI." };
  }

  componentDidCatch(error: Error, _info: ErrorInfo) {
    console.error("KPI rendering failed:", error);
  }

  render() {
    if (this.state.failed) {
      return (
        <section className="kpi-view" role="alert">
          <header className="kpi-intro">
            <div>
              <span className="kpi-eyebrow">ADYBAJAJI BUSINESS INTELLIGENCE</span>
              <h2>KPI haijaweza kuonyeshwa</h2>
              <p>Taarifa za ripoti zimepatikana, lakini kuna hitilafu wakati wa kuandaa KPI.</p>
            </div>
          </header>
          <div className="kpi-footnote">
            <b>Maelezo ya hitilafu:</b> {this.state.message}
            <p>Tafadhali jaribu kuchagua tena KPI au badilisha kipindi cha ripoti.</p>
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}
