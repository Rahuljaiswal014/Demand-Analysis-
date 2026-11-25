// Thin fetch wrapper for the FastAPI backend. Same origin (/api), JSON in and out; repeated keys for lists.

export type Params = Record<string, string | number | boolean | null | undefined | string[]>;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function toQuery(params?: Params): string {
  if (!params) return "";
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => q.append(k, x));
    else q.append(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export async function apiGet<T>(path: string, params?: Params, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api${path}${toQuery(params)}`, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

/** URL of a file download (CSV, Excel) with the same parameters as the page. */
export function downloadUrl(path: string, params?: Params): string {
  return `/api${path}${toQuery(params)}`;
}

/** POST to the API (actions: Claude calls, uploads, ingest). The X-HM-Client header marks the request as coming from this app. */
export async function apiPost<T>(path: string, params?: Params, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}${toQuery(params)}`, {
    method: "POST",
    headers: { Accept: "application/json", "X-HM-Client": "web", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const b = await res.json();
      if (b?.detail) detail = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}
