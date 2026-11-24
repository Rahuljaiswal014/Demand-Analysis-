import type { ReactNode } from "react";
import clsx from "clsx";

/** A framed panel with an optional title, note and actions (app.py `card`). */
export function Card({ title, note, actions, children, className }: {
  title?: ReactNode; note?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={clsx("rounded-xl border border-line bg-panel p-4", className)}>
      {(title || actions) && (
        <header className="mb-3 flex items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h3 className="text-[0.95rem] font-semibold text-ink">{title}</h3>}
            {note && <p className="mt-0.5 text-[0.8rem] text-muted">{note}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function SectionTitle({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return (
    <div className="mt-6 mb-2">
      <h2 className="text-[1.02rem] font-semibold text-ink">{children}</h2>
      {note && <p className="text-[0.8rem] text-muted">{note}</p>}
    </div>
  );
}

export function Caption({ children }: { children: ReactNode }) {
  return <div className="mt-2 text-[0.8rem] leading-relaxed text-muted">{children}</div>;
}
