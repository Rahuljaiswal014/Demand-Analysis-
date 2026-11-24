import type { ReactNode } from "react";
import { ApiError } from "../api/client";

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-[0.85rem] text-muted" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-line-strong border-t-accent" />
      {label ?? "Loading …"}
    </div>
  );
}

/** Information box: the reason something is not shown (st.info). */
export function InfoBox({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-accent/30 bg-accent-soft px-4 py-3 text-[0.88rem] text-ink">{children}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof ApiError ? error.message : error instanceof Error ? error.message : "Something went wrong.";
  return <div className="rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-[0.88rem] text-ink">{msg}</div>;
}

/** Render children when data is there; otherwise the loading / error state. */
export function Loadable<T>({ query, children, label }: {
  query: { data?: T; error: unknown; isPending: boolean }; children: (data: T) => ReactNode; label?: string;
}) {
  if (query.error) return <ErrorBox error={query.error} />;
  if (query.isPending || query.data === undefined) return <Spinner label={label} />;
  return <>{children(query.data)}</>;
}
