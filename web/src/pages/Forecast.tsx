import { useMemo, useState } from "react";
import { filterParams, useFilters } from "../api/filters";
import { useJob } from "../components/Claude";
import type { Metric, Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { Select, Slider, usePageParam } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";
import { EChart } from "../charts/EChart";
import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";

const LEVELS = ["Total", "Category", "Region", "Curtain type", "SKU (aliases merged)"];

interface ForecastData extends MaybeEmpty {
  groups: { value: string; label: string }[];
  group: string;
  chart: { x: string[]; actual: (number | null)[]; baseline: (number | null)[]; low: (number | null)[]; high: (number | null)[]; festive: (number | null)[] | null };
  metrics: Metric[];
  key_points: string;
  caption: string;
  table_title: string | null;
  table: Table | null;
  backtest_note: string;
  actions: string;
  actions_caption: string;
}

export default function Forecast() {
  const [level, setLevel] = usePageParam("level", "Total");
  const [horizon, setHorizon] = usePageParam("horizon", "12");
  const [group, setGroup] = usePageParam("group", "");
  const q = usePage<ForecastData>("/forecast", { level, horizon, group: group || null });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-5">
        <Select label="Forecast level" value={level} onChange={(v) => { setLevel(v); setGroup(null); }} options={LEVELS.map((v) => ({ value: v }))} />
        <Slider label="Weeks ahead" value={Number(horizon)} min={4} max={16} onChange={(v) => setHorizon(String(v))} />
        {q.data && !q.data.empty && q.data.groups.length > 0 && (
          <Select label={level} width={480} value={q.data.group} onChange={setGroup} options={q.data.groups} />
        )}
      </div>
      <Loadable query={q} label="Forecasting …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : <Body d={d} level={level} />}
      </Loadable>
    </div>
  );
}

function Body({ d, level }: { d: ForecastData; level: string }) {
  const { palette } = useTheme();
  const option = useMemo(() => {
    const c = d.chart;
    const band = c.high.map((h, i) => (h === null || c.low[i] === null ? null : h - (c.low[i] as number)));
    return {
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "" : fmtInt(v)) },
      legend: { data: ["Actual", "Baseline forecast", ...(c.festive ? ["Festive scenario (2025 uplift)"] : []), "80% band"] },
      grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: c.x, boundaryGap: false },
      yAxis: { type: "value", name: "Units / week", nameTextStyle: { color: palette.muted, align: "left" } },
      series: [
        // the 80% band: an invisible base at `low`, and the band height stacked on it
        { name: "band-base", type: "line", data: c.low, stack: "band", lineStyle: { opacity: 0 }, showSymbol: false, silent: true, tooltip: { show: false } },
        { name: "80% band", type: "line", data: band, stack: "band", lineStyle: { opacity: 0 }, showSymbol: false, areaStyle: { color: palette.series[0], opacity: 0.15 },
          itemStyle: { color: palette.series[0] }, tooltip: { show: false } },
        { name: "Actual", type: "line", data: c.actual, showSymbol: false, lineStyle: { width: 2, color: palette.ink2 }, itemStyle: { color: palette.ink2 } },
        { name: "Baseline forecast", type: "line", data: c.baseline, showSymbol: false, lineStyle: { width: 2, color: palette.series[0] }, itemStyle: { color: palette.series[0] } },
        ...(c.festive ? [{ name: "Festive scenario (2025 uplift)", type: "line", data: c.festive, showSymbol: false,
          lineStyle: { width: 2, type: "dotted", color: palette.series[1] }, itemStyle: { color: palette.series[1] } }] : []),
      ],
    };
  }, [d.chart, palette]);
  return (
    <>
      <Card><EChart option={option} height={380} /></Card>
      <KpiRow metrics={d.metrics} />
      <KeyPoints markdown={d.key_points} />
      <Caption>{d.caption}</Caption>
      {d.table && (
        <>
          <SectionTitle>{d.table_title}</SectionTitle>
          <DataTable table={d.table} height={320} search pinFirst />
        </>
      )}
      <Backtest level={level} note={d.backtest_note} />
      <SectionTitle>Suggested actions</SectionTitle>
      <KeyPoints markdown={d.actions} title="Action list" />
      <Caption>{d.actions_caption}</Caption>
      <ForecastPlan />
    </>
  );
}

function Backtest({ level, note }: { level: string; note: string }) {
  const [run, setRun] = useState(false);
  const q = usePage<Table>("/forecast/backtest", { level }, { enabled: run });
  return (
    <details className="rounded-xl border border-line bg-panel p-4">
      <summary className="cursor-pointer text-[0.92rem] font-medium">How accurate is this? (backtest on your own history)</summary>
      <div className="mt-3 space-y-3">
        {!run ? (
          <button type="button" onClick={() => setRun(true)} className="rounded-md border border-line px-3 py-1.5 text-[0.84rem] hover:border-accent">
            Run the backtest
          </button>
        ) : q.data ? <DataTable table={q.data} height={320} /> : q.error ? <InfoBox>The backtest could not run on this selection.</InfoBox> : <Spinner label="Backtesting …" />}
        <MarkdownText text={note} />
      </div>
    </details>
  );
}

/** "Ask Claude for a 12-week plan" (app.py): Claude reads the forecast, lifecycle, regional over-index and climate sensitivity. */
function ForecastPlan() {
  const { filters } = useFilters();
  const { job, run, running, error } = useJob<{ text: string }>();
  return (
    <div className="space-y-2">
      <button type="button" disabled={running} onClick={() => run("/forecast/plan", filterParams(filters))}
        className="rounded-md bg-accent px-3.5 py-1.5 text-[0.86rem] font-medium text-white hover:opacity-90 disabled:opacity-60">
        ✨ Ask Claude for a 12-week plan
      </button>
      {running && <Spinner label={`Claude is drafting the plan … ${job ? Math.round(job.seconds) : 0} s`} />}
      {error && <InfoBox>⚠️ {error}</InfoBox>}
      {job?.status === "done" && job.result && <div className="rounded-xl border border-line bg-panel p-4 text-[0.9rem]"><MarkdownText text={job.result.text} /></div>}
    </div>
  );
}
