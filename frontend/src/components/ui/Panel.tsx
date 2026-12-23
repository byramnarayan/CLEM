import type { ReactNode } from "react";
import "./ui.css";

export function Panel({ title, side, children }: { title?: string; side?: ReactNode; children: ReactNode }) {
  return (
    <section className="panel">
      {(title || side) && (
        <header className="panel-head">
          {title && <h2>{title}</h2>}
          {side}
        </header>
      )}
      {children}
    </section>
  );
}
