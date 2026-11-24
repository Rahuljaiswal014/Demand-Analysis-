import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import type { Params } from "./client";

// The global filters (the Streamlit sidebar), kept in the URL so a view can be shared and the back button works.
export interface Filters {
  start: string | null;
  end: string | null;
  category: string[];
  region: string[];
  state: string[];
  district: string[];
  sourcing: string[];
}

const LIST_KEYS = ["category", "region", "state", "district", "sourcing"] as const;
type ListKey = (typeof LIST_KEYS)[number];

export function useFilters() {
  const [sp, setSp] = useSearchParams();

  const filters: Filters = useMemo(
    () => ({
      start: sp.get("start"),
      end: sp.get("end"),
      category: sp.getAll("category"),
      region: sp.getAll("region"),
      state: sp.getAll("state"),
      district: sp.getAll("district"),
      sourcing: sp.getAll("sourcing"),
    }),
    [sp],
  );

  const setList = useCallback(
    (key: ListKey, values: string[]) =>
      setSp((prev) => {
        const next = new URLSearchParams(prev);
        next.delete(key);
        values.forEach((v) => next.append(key, v));
        return next;
      }),
    [setSp],
  );

  const setPeriod = useCallback(
    (start: string | null, end: string | null) =>
      setSp((prev) => {
        const next = new URLSearchParams(prev);
        if (start && end) {
          next.set("start", start);
          next.set("end", end);
        } else {
          next.delete("start");
          next.delete("end");
        }
        return next;
      }),
    [setSp],
  );

  const reset = useCallback(
    () =>
      setSp((prev) => {
        const next = new URLSearchParams(prev);
        ["start", "end", ...LIST_KEYS].forEach((k) => next.delete(k));
        return next;
      }),
    [setSp],
  );

  const active = !!(filters.start || LIST_KEYS.some((k) => filters[k].length));
  return { filters, setList, setPeriod, reset, active };
}

/** The filters as API query parameters. */
export function filterParams(f: Filters): Params {
  return { start: f.start, end: f.end, category: f.category, region: f.region, state: f.state, district: f.district, sourcing: f.sourcing };
}
