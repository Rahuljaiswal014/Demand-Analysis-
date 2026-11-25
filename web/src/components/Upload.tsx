import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ApiError, apiGet } from "../api/client";
import { MarkdownText } from "./KeyPoints";
import { Spinner } from "./States";
import type { JobState } from "./Claude";

// Data page "Add a new report" (app.py): upload a report, the server files and ingests it, the log shows here, then every page
// reloads with the new data.

export function Upload({ intro }: { intro: string }) {
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<JobState<{ kind: string }> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const qc = useQueryClient();
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);

  const poll = (id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const j = await apiGet<JobState<{ kind: string }>>(`/jobs/${id}`);
        setJob(j);
        if (j.status === "running") poll(id);
        else if (j.status === "done") qc.invalidateQueries();       // every page refetches; the server has reloaded the data
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    }, 1500);
  };

  const send = async () => {
    if (!file) return;
    setSending(true);
    setError(null);
    setJob(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/data/upload", { method: "POST", body: form, headers: { "X-HM-Client": "web" } });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new ApiError(res.status, body?.detail ?? res.statusText);
      setJob(body);
      poll(body.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSending(false);
    }
  };

  const running = sending || job?.status === "running";
  return (
    <div className="space-y-3 rounded-xl border border-line bg-panel p-4">
      <div className="text-[0.88rem]"><MarkdownText text={intro} /></div>
      <div className="flex flex-wrap items-center gap-3">
        <input type="file" accept=".xlsx,.txt,.tsv,.csv" disabled={running} onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-[0.84rem] file:mr-3 file:rounded-md file:border file:border-line file:bg-panel-2 file:px-3 file:py-1.5 file:text-[0.84rem]" />
        <button type="button" disabled={!file || running} onClick={send}
          className="rounded-md bg-accent px-3.5 py-1.5 text-[0.86rem] font-medium text-white disabled:opacity-50">Ingest file</button>
      </div>
      {running && <Spinner label={sending ? "Uploading …" : `Ingesting … ${job ? Math.round(job.seconds) : 0} s`} />}
      {error && <div className="text-[0.88rem]">⚠️ {error}</div>}
      {job?.status === "error" && <div className="text-[0.88rem]">⚠️ The ingest stopped: {job.error}</div>}
      {job?.status === "done" && <div className="text-[0.88rem] font-medium">Done: the new data is loaded and every page now uses it.</div>}
      {job && job.progress.length > 0 && (
        <pre className="max-h-72 overflow-auto rounded-md bg-panel-2 p-3 text-[0.76rem] leading-snug">{job.progress.join("\n")}</pre>
      )}
    </div>
  );
}
