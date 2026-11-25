import { useCallback, useEffect, useRef, useState } from "react";
import { apiGet, apiPost, type Params } from "../api/client";
import { MarkdownText } from "./KeyPoints";
import { Spinner } from "./States";

// Claude features run as background jobs on the server (20-90 seconds): start one, then poll until it is done.

export interface JobState<T> {
  id: string;
  kind: string;
  status: "running" | "done" | "error";
  progress: string[];
  result: T | null;
  error: string | null;
  seconds: number;
}

/** Start a job with POST `path`, then poll /jobs/{id} every second. `run` starts it; `job` is the latest state. */
export function useJob<T>() {
  const [job, setJob] = useState<JobState<T> | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);
  const stop = () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
  };
  useEffect(() => stop, []);

  const poll = useCallback((id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const j = await apiGet<JobState<T>>(`/jobs/${id}`);
        setJob(j);
        if (j.status === "running") poll(id);
      } catch (e) {
        setStartError(e instanceof Error ? e.message : String(e));
      }
    }, 1000);
  }, []);

  const run = useCallback(async (path: string, params?: Params, body?: unknown) => {
    stop();
    setStartError(null);
    try {
      const j = await apiPost<JobState<T>>(path, params, body);
      setJob(j);
      if (j.status === "running") poll(j.id);
      return j;
    } catch (e) {
      setStartError(e instanceof Error ? e.message : String(e));
      return null;
    }
  }, [poll]);

  const reset = useCallback(() => { stop(); setJob(null); setStartError(null); }, []);
  return { job, run, reset, running: job?.status === "running", error: startError ?? (job?.status === "error" ? job.error : null) };
}

/** "Go deeper with Claude" (app.py ai_brief): Claude narrates the tables behind the page view on screen. */
export function ClaudeBrief({ id }: { id?: string | null }) {
  const { job, run, running, error, reset } = useJob<{ text: string }>();
  useEffect(() => { reset(); }, [id, reset]);          // a new view (filters changed) clears the old answer
  if (!id) return null;
  return (
    <div className="space-y-2">
      <button type="button" disabled={running} onClick={() => run(`/ai/brief/${id}`)}
        className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.84rem] font-medium hover:border-accent hover:text-accent disabled:opacity-60">
        ✨ Go deeper with Claude
      </button>
      {running && <Spinner label={`Claude is reading the numbers … ${job ? Math.round(job.seconds) : 0} s`} />}
      {error && <div className="rounded-lg border border-line bg-panel px-4 py-3 text-[0.88rem]">⚠️ {error}</div>}
      {job?.status === "done" && job.result && (
        <div className="rounded-xl border border-line bg-panel p-4 text-[0.9rem]"><MarkdownText text={job.result.text} /></div>
      )}
    </div>
  );
}
