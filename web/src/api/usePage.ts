import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { apiGet, type Params } from "./client";
import { filterParams, useFilters } from "./filters";

/** Fetch a page endpoint with the global filters plus the page's own controls. The previous result stays on screen while a
 *  new one loads, so changing a control does not blank the page. */
export function usePage<T>(path: string, extra: Params = {}, opts: { withFilters?: boolean; enabled?: boolean } = {}) {
  const { filters } = useFilters();
  const params: Params = { ...(opts.withFilters === false ? {} : filterParams(filters)), ...extra };
  return useQuery({
    queryKey: [path, params],
    queryFn: ({ signal }) => apiGet<T>(path, params, signal),
    placeholderData: keepPreviousData,
    enabled: opts.enabled ?? true,
  });
}

/** Responses that may say "nothing to show" (app.py's st.warning / st.stop cases). */
export interface MaybeEmpty {
  empty: boolean;
  message?: string;
  /** id of the evidence behind this view, for "Go deeper with Claude" */
  brief_id?: string;
}
