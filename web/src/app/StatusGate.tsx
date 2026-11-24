import type { ReactNode } from "react";
import { useStatus } from "../api/hooks";

/** Holds the app until the backend has loaded the data (first load ~10 s), then renders it. */
export function StatusGate({ children }: { children: ReactNode }) {
  const status = useStatus();
  const s = status.data;
  if (s?.state === "ready") return <>{children}</>;
  const message = status.error
    ? "The backend is not answering. Start it with: python -m api"
    : s?.state === "error"
      ? s.message
      : s?.message ?? "Connecting to the backend …";
  return (
    <div className="flex h-full items-center justify-center">
      <div className="w-[420px] rounded-xl border border-line bg-panel p-6 text-center">
        <div className="text-[1.05rem] font-semibold">HomeMonde Demand Intelligence</div>
        <div className="mt-4 flex items-center justify-center gap-2 text-[0.88rem] text-ink-2" role="status">
          {s?.state !== "error" && !status.error && <span className="h-4 w-4 animate-spin rounded-full border-2 border-line-strong border-t-accent" />}
          {message}
        </div>
      </div>
    </div>
  );
}
