import { useQuery } from "@tanstack/react-query";
import { apiGet } from "./client";
import type { components } from "./schema";

export type Meta = components["schemas"]["Meta"];
export type Status = components["schemas"]["Status"];
// Mirrors api/schemas.py Column / Table / Metric. Replaced by the generated types once an endpoint returns them (phase 1).
export interface Column {
  key: string;
  label: string;
  type: "number" | "text" | "date" | "bool";
  format?: string | null;
}
export interface Table {
  columns: Column[];
  rows: unknown[][];
  total: number;
}
export interface Metric {
  label: string;
  value: string;
  help?: string | null;
}

export function useStatus() {
  return useQuery({
    queryKey: ["status"],
    queryFn: ({ signal }) => apiGet<Status>("/status", undefined, signal),
    refetchInterval: (q) => (q.state.data?.state === "ready" ? 30_000 : 1_500),
    staleTime: 0,
  });
}

export function useMeta(enabled = true) {
  return useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => apiGet<Meta>("/meta", undefined, signal),
    enabled,
    staleTime: 5 * 60_000,
  });
}
