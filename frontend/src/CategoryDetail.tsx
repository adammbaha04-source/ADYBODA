import "./CategoryDetail.css";

export interface DebtPayment {
  id: number;
  amount: number;
  paid_on: string;
  note: string;
}

// Structural type: any debt record with these fields can be shown here.
export interface DetailDebt {
  id: number;
  creditor: string;
  description: string;
  amount: number;
  date_incurred: string;
  due_date: string | null;
  paid_total: number;
  balance: number;
  status: "unpaid" | "partial" | "paid";
  is_overdue: boolean;
  /** Deni linalokua kila siku (Maegesho). Linaweza kusahihishwa kwa mkono. */
  daily_rate?: number | null;
  /** Malipo yote ya deni hili. */
  payments?: DebtPayment[];
}

interface Props<T extends DetailDebt> {
  title: string;
  sub: string;
  /** Header of the second column, e.g. "Kifaa", "Maelezo", "Kazi". */
  secondColumn: string;
  debts: T[];
  onBack: () => void;
  onPay: (d: T) => void;
  /** Inaonyesha kitufe cha "Sahihisha" kwa madeni yanayokua kila siku. */
  onAdjust?: (d: T) => void;
}

type Tone = "blue" | "green" | "orange" | "red" | "pink" | "grey";

const fmt = (n: number) => `TSh ${n.toLocaleString("en-US")}`;

const fmtDate = (iso: string) => {
  const [y, m, d] = iso.split("-");
  return `${d}-${m}-${y}`;
};

// Today's date on the phone's clock (not UTC), as yyyy-mm-dd, so deadlines compare correctly.
const localToday = (): string => {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

function isLate(d: DetailDebt, today: string): boolean {
  return d.balance > 0 && (d.is_overdue || (d.due_date !== null && d.due_date < today));
}

function statusOf(d: DetailDebt, today: string): { label: string; tone: Tone } {
  if (d.balance <= 0) return { label: "Imelipwa", tone: "green" };
  if (isLate(d, today)) return { label: "Imechelewa", tone: "red" };
  if (d.status === "partial") return { label: "Imelipwa sehemu", tone: "orange" };
  return { label: "Haijalipwa", tone: "blue" };
}

function deadlineOf(d: DetailDebt, today: string): { label: string; tone: Tone } {
  if (!d.due_date) return { label: "Hakuna deadline", tone: "grey" };
  if (d.balance <= 0) return { label: "Imekamilika", tone: "green" };
  if (isLate(d, today)) return { label: "Muda umepita", tone: "red" };
  return { label: "Bado muda upo", tone: "pink" };
}

function Donut({ percent }: { percent: number }) {
  const r = 40;
  const c = 2 * Math.PI * r;
  const paidLen = (Math.min(100, Math.max(0, percent)) / 100) * c;
  return (
    <svg viewBox="0 0 100 100" className="cd-donut" aria-label={`${Math.round(percent)}% imelipwa`}>
      <circle cx="50" cy="50" r={r} className="cd-donut-track" />
      <circle
        cx="50"
        cy="50"
        r={r}
        className="cd-donut-paid"
        strokeDasharray={`${paidLen} ${c}`}
        transform="rotate(-90 50 50)"
      />
      <text x="50" y="57" textAnchor="middle" className="cd-donut-text">
        {Math.round(percent)}%
      </text>
    </svg>
  );
}

export default function CategoryDetail<T extends DetailDebt>({
  title,
  sub,
  secondColumn,
  debts,
  onBack,
  onPay,
  onAdjust,
}: Props<T>) {
  const today = localToday();

  const total = debts.reduce((a, d) => a + d.amount, 0);
  const paid = debts.reduce((a, d) => a + d.paid_total, 0);
  const balance = debts.reduce((a, d) => a + d.balance, 0);
  const percent = total > 0 ? (paid / total) * 100 : 0;

  // Next deadline among debts still owed, for the total row.
  const nextDue = debts
    .filter((d) => d.balance > 0 && d.due_date)
    .map((d) => d.due_date as string)
    .sort()[0];

  return (
    <div className="cd">
      <div className="cd-head">
        <button className="cd-back" onClick={onBack}>‹ Rudi</button>
        <h1 className="cd-title">{title}</h1>
      </div>
      <p className="cd-sub">{sub}</p>

      <section className="cd-summary">
        <div className="cd-summary-left">
          <Donut percent={percent} />
          <div className="cd-legend">
            <div>
              <span className="cd-dot cd-dot-blue" />
              <span>Imelipwa</span>
              <b>{fmt(paid)}</b>
              <small>({Math.round(percent)}%)</small>
            </div>
            <div>
              <span className="cd-dot cd-dot-grey" />
              <span>Baki</span>
              <b>{fmt(balance)}</b>
              <small>({Math.round(100 - percent)}%)</small>
            </div>
          </div>
        </div>
        <div className="cd-summary-right">
          <span>Jumla ya Deni</span>
          <strong>{fmt(total)}</strong>
        </div>
      </section>

      <section className="cd-cards">
        <div className="cd-card cd-card-blue">
          <span className="cd-card-icon">✓</span>
          <div>
            <span>Kiasi Kilicholipwa</span>
            <strong>{fmt(paid)}</strong>
            <small>({Math.round(percent)}%)</small>
          </div>
        </div>
        <div className="cd-card cd-card-orange">
          <span className="cd-card-icon">▣</span>
          <div>
            <span>Deni Lililobaki</span>
            <strong>{fmt(balance)}</strong>
            <small>({Math.round(100 - percent)}%)</small>
          </div>
        </div>
      </section>

      {debts.length === 0 ? (
        <p className="cd-empty">Hakuna records kwenye kundi hili.</p>
      ) : (
        <>
          <section className="cd-list">
            {debts.map((d) => {
              const st = statusOf(d, today);
              const dl = deadlineOf(d, today);
              const late = isLate(d, today);
              // Malipo: la zamani juu, jipya chini.
              const payments = [...(d.payments ?? [])].sort(
                (a, b) => a.paid_on.localeCompare(b.paid_on) || a.id - b.id
              );
              return (
                <article key={d.id} className="cd-item-card">
                  <header className="cd-item-head">
                    <div className="cd-item-name">
                      <span className="cd-item">{d.description || "-"}</span>
                      <small className="cd-creditor">{d.creditor}</small>
                    </div>
                    <span className="cd-item-date">{fmtDate(d.date_incurred)}</span>
                  </header>

                  <div className="cd-item-amounts">
                    <div>
                      <span className="cd-label">Deni</span>
                      <b>{fmt(d.amount)}</b>
                    </div>
                    <div>
                      <span className="cd-label">Baki</span>
                      <b className={d.balance > 0 ? "cd-owed" : "cd-clear"}>{fmt(d.balance)}</b>
                    </div>
                  </div>

                  {payments.length > 0 && (
                    <div className="cd-payments">
                      <span className="cd-label">Malipo</span>
                      <ul>
                        {payments.map((p) => (
                          <li key={p.id}>
                            <span>
                              {fmtDate(p.paid_on)}
                              {p.note ? ` · ${p.note}` : ""}
                            </span>
                            <b>- {fmt(p.amount)}</b>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <footer className="cd-item-foot">
                    <div className="cd-pills">
                      <span className={`cd-pill cd-${st.tone}`}>{st.label}</span>
                      <span className={`cd-pill cd-${dl.tone}`}>{dl.label}</span>
                      <span className={`cd-date ${late ? "cd-late" : ""}`}>
                        {d.due_date ? fmtDate(d.due_date) : "-"}
                      </span>
                    </div>
                    <div className="cd-actions">
                      {d.balance > 0 && (
                        <button className="cd-pay" onClick={() => onPay(d)}>Lipa</button>
                      )}
                      {onAdjust && d.daily_rate ? (
                        <button className="cd-pay cd-pay-alt" onClick={() => onAdjust(d)}>Sahihisha</button>
                      ) : null}
                    </div>
                  </footer>
                </article>
              );
            })}
          </section>

          <section className="cd-total">
            <span>Jumla iliyobaki</span>
            <b>{fmt(balance)}</b>
            <span className="cd-date">{nextDue ? fmtDate(nextDue) : "-"}</span>
          </section>
        </>
      )}
    </div>
  );
}
