import type { Metric } from "../api/hooks";

/** One KPI tile: label, value as the server formatted it, optional help on hover (st.metric). */
export function KpiCard({ metric }: { metric: Metric }) {
  return (
    <div className="rounded-xl border border-line bg-panel px-4 py-3" title={metric.help ?? undefined}>
      <div className="flex items-center gap-1 text-[0.78rem] text-muted">
        <span className="truncate">{metric.label}</span>
        {metric.help && <span aria-label={metric.help} className="cursor-help rounded-full border border-line-strong px-1 text-[0.65rem] leading-4">?</span>}
      </div>
      <div className="tabular mt-1 text-[1.5rem] leading-tight font-semibold text-ink">{metric.value}</div>
    </div>
  );
}

export function KpiRow({ metrics }: { metrics: Metric[] }) {
  return (
    <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.min(metrics.length, 6)}, minmax(0, 1fr))` }}>
      {metrics.map((m) => (
        <KpiCard key={m.label} metric={m} />
      ))}
    </div>
  );
}
