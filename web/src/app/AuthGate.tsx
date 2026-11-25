import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { apiGet, apiPost } from "../api/client";

// Viewer gate: when the server has APP_PASSWORD set, ask for it once per browser session (as the earlier dashboard did).
// Without it (as on the office computer) the app opens straight away.

interface AuthStatus { required: boolean; signed_in: boolean }

export function useAuth() {
  return useQuery({ queryKey: ["auth"], queryFn: () => apiGet<AuthStatus>("/auth/status"), staleTime: Infinity, retry: 3 });
}

export function AuthGate({ children }: { children: ReactNode }) {
  const auth = useAuth();
  if (auth.data && auth.data.signed_in) return <>{children}</>;
  if (auth.data) return <SignIn />;
  return (
    <div className="flex h-full items-center justify-center text-[0.9rem] text-ink-2" role="status">
      {auth.error ? "The backend is not answering. Start the app again." : "Connecting …"}
    </div>
  );
}

function SignIn() {
  const qc = useQueryClient();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost("/auth/login", undefined, { password });
      setPassword("");
      await qc.invalidateQueries();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex h-full items-center justify-center">
      <form onSubmit={submit} className="w-[380px] space-y-4 rounded-xl border border-line bg-panel p-6">
        <div>
          <div className="text-[1.05rem] font-semibold">HomeMonde Demand Intelligence</div>
          <div className="text-[0.82rem] text-muted">Ask the HomeMonde founder's office for access.</div>
        </div>
        <label className="block">
          <span className="mb-1 block text-[0.78rem] text-muted">Password</span>
          <input type="password" autoFocus autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-md border border-line bg-page px-3 py-2 text-[0.9rem] outline-none focus:border-accent" />
        </label>
        {error && <div className="text-[0.84rem] text-[var(--bad,#c62828)]">{error}</div>}
        <button type="submit" disabled={busy || !password}
          className="w-full rounded-md bg-accent px-3 py-2 text-[0.9rem] font-medium text-white disabled:opacity-50">Open dashboard</button>
      </form>
    </div>
  );
}
