import { useEffect, useRef, useState } from "react";
import type { Table } from "../api/hooks";
import { apiPost } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import { usePage } from "../api/usePage";
import { Caption } from "../components/Card";
import { useJob } from "../components/Claude";
import { DataTable } from "../components/DataTable";
import { MarkdownText } from "../components/KeyPoints";
import { Loadable, Spinner } from "../components/States";
import { downloadText } from "../lib/format";

// AI analyst (app.py "AI analyst"): ask in plain language; Claude queries the cleaned data with read-only SQL and shows every query.
// The conversation lives in this browser tab (sessionStorage) and on the server (Claude's memory of it) until "New conversation".

interface Info { caption: string; starters: { label: string; question: string }[]; filtered: boolean; view: string }
interface Answer { text: string; followups: string[]; queries: string[]; rows: Table | null }
type Turn = { role: "user"; text: string } | ({ role: "assistant" } & Answer);

const KEY = "hm.analyst";

function load(): { session: string; chat: Turn[] } {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    /* storage blocked or unreadable: start fresh */
  }
  return { session: crypto.randomUUID(), chat: [] };
}

export default function Analyst() {
  const info = usePage<Info>("/ai/analyst");
  const { filters } = useFilters();
  const [state, setState] = useState(load);
  const [scoped, setScoped] = useState<boolean | null>(null);
  const [draft, setDraft] = useState("");
  const { job, run, running, error, reset } = useJob<Answer>();
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(state));
    } catch {
      /* the chat still works for this visit */
    }
  }, [state]);
  useEffect(() => {
    if (job?.status === "done" && job.result) {
      setState((s) => ({ ...s, chat: [...s.chat, { role: "assistant", ...job.result! }] }));
      reset();
    } else if (job?.status === "error") {
      setState((s) => ({ ...s, chat: [...s.chat, { role: "assistant", text: `⚠️ ${job.error}`, followups: [], queries: [], rows: null }] }));
      reset();
    }
  }, [job, reset]);
  // braces matter: newer browsers return a Promise from scrollIntoView, which React would try to call as a cleanup
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [state.chat.length, job?.progress.length]);

  const ask = (question: string, filtered: boolean) => {
    const q = question.trim();
    if (!q || running) return;
    setState((s) => ({ ...s, chat: [...s.chat, { role: "user", text: q }] }));
    setDraft("");
    run("/ai/analyst/ask", filterParams(filters), { session: state.session, question: q, scoped: (scoped ?? filtered) && filtered });
  };
  const newConversation = async () => {
    try {
      await apiPost("/ai/analyst/reset", { session: state.session });
    } catch {
      /* the server forgets old conversations on its own */
    }
    reset();
    setState({ session: crypto.randomUUID(), chat: [] });
  };
  const last = [...state.chat].reverse().find((t) => t.role === "assistant") as (Answer & { role: "assistant" }) | undefined;

  return (
    <Loadable query={info} label="Loading …">
      {(d) => (
        <div className="mx-auto max-w-[1100px] space-y-4">
          <Caption>{d.caption}</Caption>
          <label className={`flex items-center gap-2 text-[0.86rem] ${d.filtered ? "" : "opacity-50"}`}
            title="When on, Claude is told which period / category / place you are looking at and answers within it.">
            <input type="checkbox" disabled={!d.filtered} checked={(scoped ?? d.filtered) && d.filtered} onChange={(e) => setScoped(e.target.checked)}
              className="accent-[var(--accent)]" />
            Scope questions to my filters {d.filtered && <span className="text-muted">({d.view})</span>}
          </label>

          {state.chat.length === 0 && (
            <div>
              <div className="mb-2 text-[0.92rem] font-semibold">Start with one of these, or type your own question below</div>
              <div className="grid grid-cols-3 gap-2">
                {d.starters.map((s) => (
                  <button key={s.label} type="button" onClick={() => ask(s.question, d.filtered)}
                    className="rounded-lg border border-line bg-panel px-3 py-2.5 text-left text-[0.86rem] hover:border-accent">{s.label}</button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            {state.chat.map((t, i) => t.role === "user" ? (
              <div key={i} className="ml-auto w-fit max-w-[80%] rounded-xl bg-accent-soft px-4 py-2.5 text-[0.9rem]">{t.text}</div>
            ) : (
              <div key={i} className="rounded-xl border border-line bg-panel p-4 text-[0.9rem]">
                <MarkdownText text={t.text} />
                {t.queries.length > 0 && (
                  <details className="mt-3">
                    <summary className="cursor-pointer text-[0.82rem] text-muted">
                      How this was worked out · {t.queries.length} quer{t.queries.length === 1 ? "y" : "ies"}
                    </summary>
                    <div className="mt-2 space-y-2">
                      {t.queries.map((sql, j) => <pre key={j} className="overflow-x-auto rounded-md bg-panel-2 p-2.5 text-[0.78rem]">{sql}</pre>)}
                      {t.rows && <><div className="text-[0.84rem] font-semibold">Rows behind the last query</div>
                        <DataTable table={t.rows} height={Math.min(320, 38 * (t.rows.rows.length + 1) + 4)} /></>}
                    </div>
                  </details>
                )}
              </div>
            ))}
            {running && (
              <div className="rounded-xl border border-line bg-panel p-4">
                <Spinner label={job?.progress.length ? `Running query ${job.progress.length} …` : "Thinking …"} />
                {job?.progress.map((sql, j) => <pre key={j} className="mt-2 overflow-x-auto rounded-md bg-panel-2 p-2.5 text-[0.78rem]">{sql}</pre>)}
              </div>
            )}
            {error && !running && <div className="rounded-lg border border-line bg-panel px-4 py-3 text-[0.88rem]">⚠️ {error}</div>}
          </div>

          {!running && last && last.followups.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[0.76rem] text-muted">Suggested next questions</div>
              {last.followups.map((q) => (
                <button key={q} type="button" onClick={() => ask(q, d.filtered)}
                  className="block rounded-md border border-line bg-panel px-3 py-1.5 text-left text-[0.84rem] hover:border-accent">↳ {q}</button>
              ))}
            </div>
          )}

          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(draft, d.filtered); }}>
            <input value={draft} onChange={(e) => setDraft(e.target.value)} disabled={running} maxLength={2000}
              placeholder="Ask about products, places, months, weather, lifecycle, forecast …"
              className="flex-1 rounded-lg border border-line bg-panel px-3.5 py-2.5 text-[0.9rem] outline-none focus:border-accent disabled:opacity-60" />
            <button type="submit" disabled={running || !draft.trim()}
              className="rounded-lg bg-accent px-4 text-[0.88rem] font-medium text-white disabled:opacity-50">Ask</button>
          </form>

          {state.chat.length > 0 && (
            <div className="flex gap-2">
              <button type="button" className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.82rem] hover:border-accent"
                onClick={() => downloadText(state.chat.map((t) => (t.role === "user" ? "**You:** " : "**Analyst:** ") + t.text).join("\n\n"), "analyst_chat.md")}>
                Download chat
              </button>
              <button type="button" onClick={newConversation} disabled={running}
                className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.82rem] hover:border-accent disabled:opacity-60">New conversation</button>
            </div>
          )}
          <div ref={bottom} />
        </div>
      )}
    </Loadable>
  );
}
