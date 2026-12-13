import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import "./app-dialog.css";
type Props = { title: string; onClose: () => void; children: ReactNode; size?: "small" | "medium" | "large" };
/** Shared application dialog for create/edit forms. */
export default function AppDialog({ title, onClose, children, size = "medium" }: Props) {
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKeyDown);
    return () => { document.body.style.overflow = previous; window.removeEventListener("keydown", onKeyDown); };
  }, [onClose]);
  return createPortal(
    <div className="app-dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className={`app-dialog app-dialog-${size}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="app-dialog-header"><h2>{title}</h2><button type="button" className="app-dialog-close" onClick={onClose} aria-label="Funga dialog">×</button></header>
        <div className="app-dialog-content">{children}</div>
      </section>
    </div>, document.body);
}