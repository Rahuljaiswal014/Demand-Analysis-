import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import clsx from "clsx";
import { useQueryClient } from "@tanstack/react-query";
import { apiPost } from "../api/client";
import { useAuth } from "./AuthGate";
import { useMeta } from "../api/hooks";
import { FilterBar } from "../components/FilterBar";
import { ErrorBox, Spinner } from "../components/States";
import { useTheme } from "../lib/theme";
import { GROUPS, PAGES } from "./routes";

const SIDEBAR_KEY = "hm.sidebar.collapsed";

/** Sidebar open/closed, remembered in this browser (a convenience only: if storage is blocked it simply starts open). */
function useSidebar(): [boolean, () => void] {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(SIDEBAR_KEY) === "1";
    } catch {
      return false;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_KEY, collapsed ? "1" : "0");
    } catch {
      /* storage blocked: keep the state for this visit only */
    }
  }, [collapsed]);
  // Ctrl+B (Cmd+B on Mac) toggles it, as in most editors
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setCollapsed((c) => !c);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return [collapsed, () => setCollapsed((c) => !c)];
}

function Chevron({ left }: { left: boolean }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d={left ? "M10 3 5 8l5 5" : "m6 3 5 5-5 5"} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Layout() {
  const meta = useMeta();
  const [collapsed, toggleSidebar] = useSidebar();
  const auth = useAuth();
  const qc = useQueryClient();
  const signOut = async () => {
    try {
      await apiPost("/auth/logout");
    } finally {
      qc.clear();
      qc.invalidateQueries({ queryKey: ["auth"] });
    }
  };
  const { mode, toggle } = useTheme();
  const { pathname, search } = useLocation();
  const current = PAGES.find((p) => pathname === `/${p.slug}`);

  return (
    <div className="flex h-full">
      {collapsed ? (
        <aside className="flex w-11 shrink-0 flex-col items-center border-r border-line bg-sidebar pt-4">
          <button type="button" onClick={toggleSidebar} title="Show the sidebar (Ctrl+B)" aria-label="Show the sidebar" aria-expanded={false}
            className="rounded-md p-1.5 text-ink-2 hover:bg-panel-2 hover:text-ink">
            <Chevron left={false} />
          </button>
          <div className="mt-4 text-[0.72rem] font-semibold tracking-wider text-muted [writing-mode:vertical-rl]">HomeMonde</div>
        </aside>
      ) : (
      <aside className="flex w-60 shrink-0 flex-col border-r border-line bg-sidebar">
        <div className="flex items-start justify-between px-5 pt-5 pb-4">
          <div>
            <div className="text-[1.02rem] font-semibold">HomeMonde</div>
            <div className="text-[0.78rem] text-muted">Demand Intelligence</div>
          </div>
          <button type="button" onClick={toggleSidebar} title="Hide the sidebar (Ctrl+B)" aria-label="Hide the sidebar" aria-expanded={true}
            className="-mr-2 rounded-md p-1.5 text-ink-2 hover:bg-panel-2 hover:text-ink">
            <Chevron left={true} />
          </button>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4" aria-label="Pages">
          {GROUPS.map((g) => (
            <div key={g.name} className="mb-3">
              <div className="px-2 pb-1 text-[0.68rem] font-semibold tracking-wider text-muted uppercase">{g.name}</div>
              {g.pages.map((p) => (
                <NavLink
                  key={p.slug}
                  to={{ pathname: `/${p.slug}`, search }}
                  className={({ isActive }) =>
                    clsx("block rounded-md px-2 py-1.5 text-[0.86rem]", isActive ? "bg-accent-soft font-medium text-accent" : "text-ink-2 hover:bg-panel-2 hover:text-ink")}
                >
                  {p.title}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="border-t border-line px-5 py-3 text-[0.72rem] leading-snug text-muted">
          {meta.data?.data_caption}
          {auth.data?.required && (
            <button type="button" onClick={signOut} className="mt-2 block text-[0.76rem] text-accent hover:underline">Sign out</button>
          )}
        </div>
      </aside>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-line bg-page px-6 pt-4 pb-3">
          <div className="mb-3 flex items-center justify-between">
            <h1 className="text-[1.45rem] font-semibold tracking-tight">{current?.title ?? "HomeMonde Demand Intelligence"}</h1>
            <button type="button" onClick={toggle} className="rounded-md border border-line px-2.5 py-1 text-[0.8rem] text-ink-2 hover:border-accent"
              aria-label="Switch between light and dark">
              {mode === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>
          {meta.data ? <FilterBar meta={meta.data} /> : meta.error ? <ErrorBox error={meta.error} /> : <Spinner label="Loading the filters …" />}
        </header>
        <main className="flex-1 overflow-y-auto px-6 py-5">
          <div className={clsx("mx-auto", collapsed ? "max-w-[1760px]" : "max-w-[1500px]")}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
