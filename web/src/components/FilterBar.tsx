import { useMemo } from "react";
import type { Meta } from "../api/hooks";
import { useFilters } from "../api/filters";
import { MultiSelect } from "./MultiSelect";

/** The global filters (the Streamlit sidebar): period, category, region, state, district (listed for the chosen states), sourcing. */
export function FilterBar({ meta }: { meta: Meta }) {
  const { filters, setList, setPeriod, reset, active } = useFilters();
  const start = filters.start ?? meta.data_from;
  const end = filters.end ?? meta.data_to;
  const districts = useMemo(
    () => (filters.state.length ? [...new Set(filters.state.flatMap((s) => meta.districts_by_state[s] ?? []))].sort() : meta.districts),
    [filters.state, meta],
  );
  const onDate = (which: "start" | "end", v: string) => {
    const s = which === "start" ? v : start;
    const e = which === "end" ? v : end;
    if (!s || !e) return;
    // the whole data span is the default: keep the URL clean when it is picked again
    if (s === meta.data_from && e === meta.data_to) setPeriod(null, null);
    else setPeriod(s, e);
  };

  return (
    <div className="flex flex-wrap items-end gap-3">
      <div>
        <label className="mb-0.5 block text-[0.72rem] text-muted">Period</label>
        <div className="flex items-center gap-1">
          <input type="date" value={start} min={meta.data_from} max={end} onChange={(e) => onDate("start", e.target.value)}
            className="rounded-md border border-line bg-panel px-2 py-1.5 text-[0.84rem]" />
          <span className="text-muted">–</span>
          <input type="date" value={end} min={start} max={meta.data_to} onChange={(e) => onDate("end", e.target.value)}
            className="rounded-md border border-line bg-panel px-2 py-1.5 text-[0.84rem]" />
        </div>
      </div>
      <MultiSelect label="Category" options={meta.categories} value={filters.category} onChange={(v) => setList("category", v)} placeholder="All categories" />
      <MultiSelect label="Region" options={meta.regions} value={filters.region} onChange={(v) => setList("region", v)} placeholder="All regions" width={160} />
      <MultiSelect label="State" options={meta.states} value={filters.state} onChange={(v) => setList("state", v)} placeholder="All states" />
      <MultiSelect label="District" options={districts} value={filters.district} onChange={(v) => setList("district", v)} placeholder="All districts" />
      {meta.sourcing.length > 0 && (
        <MultiSelect label="Sourcing" options={meta.sourcing} value={filters.sourcing} onChange={(v) => setList("sourcing", v)}
          placeholder="In-house and outsourced" help={meta.sourcing_help} />
      )}
      {active && (
        <button type="button" onClick={reset} className="mb-1 text-[0.82rem] text-accent hover:underline">Reset filters</button>
      )}
    </div>
  );
}
