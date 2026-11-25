import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import type { Table } from "../api/hooks";
import { usePage } from "../api/usePage";
import { downloadText } from "../lib/format";
import { Caption, Card } from "../components/Card";
import { useJob } from "../components/Claude";
import { DataTable } from "../components/DataTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { Select, Tabs, usePageParam } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";

// AI suggestions (app.py "AI suggestions"): six Claude-written plans from fixed evidence tables. Plans are saved on the server,
// so they are still there next time (and for anyone else using the tool).

type Kind = "weekly" | "festive" | "place" | "product" | "fabric" | "outsource";

interface SuggestionsData {
  caption: string;
  tabs: { kind: Kind; title: string; button: string }[];
  places: Record<"State" | "Region", string[]>;
  skus: { value: string; label: string }[];
  fabric_loaded: boolean;
  outsource_loaded: boolean;
  actions: string;
}

interface PlanData {
  key: string;
  label: string;
  text: string | null;
  generated: string | null;
  evidence: { name: string; table: Table }[];
}

export default function AiSuggestions() {
  const q = usePage<SuggestionsData>("/ai/suggestions");
  const [tab, setTab] = usePageParam("tab", "This week's priorities");
  return (
    <Loadable query={q} label="Loading …">
      {(d) => {
        const current = d.tabs.find((t) => t.title === tab) ?? d.tabs[0];
        return (
          <div className="space-y-4">
            <Caption>{d.caption}</Caption>
            <Tabs tabs={d.tabs.map((t) => t.title)} value={current.title} onChange={(t) => setTab(t === d.tabs[0].title ? null : t)} />
            {current.kind === "place" ? <PlacePlan d={d} button={current.button} />
              : current.kind === "product" ? <ProductPlan d={d} button={current.button} />
              : current.kind === "fabric" && !d.fabric_loaded ? <InfoBox>Load the fabric sheet first (see the Data page).</InfoBox>
              : current.kind === "outsource" && !d.outsource_loaded ? <InfoBox>Load the outsource sheet first (see the Data page).</InfoBox>
              : <Plan kind={current.kind} button={current.button} />}
            <hr className="border-line" />
            <KeyPoints markdown={d.actions} title="Rule-based action list (no AI, always current)" />
          </div>
        );
      }}
    </Loadable>
  );
}

function PlacePlan({ d, button }: { d: SuggestionsData; button: string }) {
  const [level, setLevel] = usePageParam("level", "State");
  const [state, setState] = usePageParam("state", d.places.State[0] ?? "");
  const [place, setPlace] = usePageParam("place", "");
  const districts = usePage<string[]>("/ai/districts", { state }, { withFilters: false, enabled: level === "District" && !!state });
  const options = level === "District" ? districts.data ?? [] : d.places[level as "State" | "Region"] ?? [];
  const pick = options.includes(place) ? place : options[0] ?? "";
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4">
        <Select label="Level" value={level} width={140} onChange={(v) => { setLevel(v); setPlace(null); }} options={["State", "Region", "District"].map((v) => ({ value: v }))} />
        {level === "District" && <Select label="State" value={state} width={260} onChange={(v) => { setState(v); setPlace(null); }} options={d.places.State.map((v) => ({ value: v }))} />}
        <Select label={level} value={pick} width={300} onChange={setPlace} options={options.map((v) => ({ value: v }))} />
      </div>
      {pick ? <Plan kind="place" button={button} extra={{ level, place: pick }} /> : <Spinner />}
    </div>
  );
}

function ProductPlan({ d, button }: { d: SuggestionsData; button: string }) {
  const [sku, setSku] = usePageParam("sku", d.skus[0]?.value ?? "");
  return (
    <div className="space-y-4">
      <Select label="SKU (aliases merged)" value={sku} width={640} onChange={setSku} options={d.skus} />
      <Plan kind="product" button={button} extra={{ sku }} />
    </div>
  );
}

/** One plan: the saved one (with when it was written), a button to write or rewrite it, and the evidence Claude was given. */
function Plan({ kind, button, extra = {} }: { kind: Kind; button: string; extra?: Record<string, string> }) {
  const params = { kind, ...extra };
  const q = usePage<PlanData>("/ai/plan", params, { withFilters: false });
  const qc = useQueryClient();
  const { job, run, running, error, reset } = useJob<{ key: string }>();
  useEffect(() => { reset(); }, [JSON.stringify(params), reset]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (job?.status === "done") qc.invalidateQueries({ queryKey: ["/ai/plan"] });    // show the newly saved plan
  }, [job?.status, qc]);
  return (
    <Loadable query={q}>
      {(p) => (
        <div className="space-y-3">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-[1.05rem] font-semibold">{p.label}</h3>
              {p.generated && <div className="text-[0.76rem] text-muted">generated {p.generated}</div>}
            </div>
            <button type="button" disabled={running} onClick={() => run("/ai/plan", params)}
              className={p.text ? "rounded-md border border-line bg-panel px-3 py-1.5 text-[0.84rem] hover:border-accent disabled:opacity-60"
                : "rounded-md bg-accent px-3.5 py-1.5 text-[0.86rem] font-medium text-white hover:opacity-90 disabled:opacity-60"}>
              {p.text ? "↻ Regenerate" : button}
            </button>
          </div>
          {running && <Spinner label={`Claude is building the plan (usually 40-90 seconds) … ${job ? Math.round(job.seconds) : 0} s`} />}
          {error && <InfoBox>⚠️ {error}</InfoBox>}
          {p.text ? (
            <>
              <Card><div className="text-[0.9rem]"><MarkdownText text={p.text} /></div></Card>
              <button type="button" onClick={() => downloadText(p.text!, `${p.key}.md`)}
                className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.82rem] font-medium hover:border-accent hover:text-accent">
                Download (.md)
              </button>
              <details className="rounded-xl border border-line bg-panel p-4">
                <summary className="cursor-pointer text-[0.9rem] font-medium">Evidence Claude was given</summary>
                <div className="mt-3 space-y-4">
                  {p.evidence.map((e) => (
                    <div key={e.name}>
                      <div className="mb-1 text-[0.86rem] font-semibold">{e.name}</div>
                      <DataTable table={e.table} height={Math.min(300, 38 * (e.table.rows.length + 1) + 4)} />
                    </div>
                  ))}
                </div>
              </details>
            </>
          ) : !running && <InfoBox>No plan yet. Click the button to have Claude write one.</InfoBox>}
        </div>
      )}
    </Loadable>
  );
}
