import { useMemo, useState } from "react";
import { downloadUrl } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { HeatTable, type Heat } from "../components/HeatTable";
import { MarkdownText } from "../components/KeyPoints";
import { Select, Slider, Tabs, usePageParam, Warning } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";
import { EChart } from "../charts/EChart";
import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";
import { ClaudeBrief } from "../components/Claude";

interface MlData extends MaybeEmpty {
  growth_help: string;
  total: { x: string[]; actual: (number | null)[]; predicted: (number | null)[]; start: string };
  regions: { name: string; color: number; actual: (number | null)[]; predicted: (number | null)[] }[];
  regions_caption: string;
  yearly: Table;
  yearly_caption: string;
  shape: Heat | null;
  shape_caption: string;
  detail: Table;
  drivers: Record<"temperature" | "rain" | "diwali", Heat>;
  driver_captions: Record<"temperature" | "rain" | "diwali", string>;
  warning: string;
  validation_note: string;
  outlook: string;
}
interface Validation { blocked: Table; holdout: string; tail: Table }

const DRIVER_TABS = { Temperature: "temperature", Rain: "rain", "Around Diwali": "diwali" } as const;

export default function FutureYears() {
  const [until, setUntil] = usePageParam("until", "2028-12-31");
  const [growth, setGrowth] = usePageParam("growth", "0");
  const q = usePage<MlData>("/ml", { until, growth });
  const { filters } = useFilters();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-5">
        <Select label="Predict until" width={160} value={until} onChange={setUntil}
          options={[{ value: "2027-12-31", label: "Dec 2027" }, { value: "2028-12-31", label: "Dec 2028" }]} />
        <Slider label="Assumed underlying growth, % per year" width={340} value={Number(growth)} min={-30} max={50} step={5}
          onChange={(v) => setGrowth(String(v))} help={q.data?.growth_help} suffix="%" />
      </div>
      <Loadable query={q} label="Predicting the coming years …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
          <Body d={d} csv={downloadUrl("/ml/prediction.csv", { ...filterParams(filters), until, growth })} />
        )}
      </Loadable>
    </div>
  );
}

function Body({ d, csv }: { d: MlData; csv: string }) {
  const { palette } = useTheme();
  const [tab, setTab] = useState<keyof typeof DRIVER_TABS>("Temperature");
  const mark = (start: string) => ({ markLine: { silent: true, symbol: "none", lineStyle: { color: palette.axis, type: "dashed" },
    label: { formatter: "predicted →", color: palette.muted }, data: [{ xAxis: start }] } });
  const base = { tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "" : fmtInt(v)) },
    xAxis: { type: "category", data: d.total.x, boundaryGap: false },
    yAxis: { type: "value", name: "Units / month", nameTextStyle: { color: palette.muted, align: "left" } } };
  const total = useMemo(() => ({ ...base, legend: { data: ["Actual", "Predicted"] }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    series: [
      { name: "Actual", type: "line", data: d.total.actual, symbolSize: 6, lineStyle: { width: 2, color: palette.ink2 }, itemStyle: { color: palette.ink2 }, ...mark(d.total.start) },
      { name: "Predicted", type: "line", data: d.total.predicted, symbolSize: 6, lineStyle: { width: 2, color: palette.series[0] }, itemStyle: { color: palette.series[0] } },
    ] }), [d, palette]);
  const byRegion = useMemo(() => ({ ...base, legend: { data: d.regions.map((r) => r.name) }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    series: d.regions.flatMap((r, i) => [
      { name: r.name, type: "line", data: r.actual, showSymbol: false, lineStyle: { width: 2, color: palette.series[r.color % 8] }, itemStyle: { color: palette.series[r.color % 8] },
        ...(i === 0 ? mark(d.total.start) : {}) },
      { name: r.name, type: "line", data: r.predicted, showSymbol: false, lineStyle: { width: 2, type: "dotted", color: palette.series[r.color % 8] },
        itemStyle: { color: palette.series[r.color % 8] } },
    ]) }), [d, palette]);
  const key = DRIVER_TABS[tab];
  return (
    <>
      <Card title="Units per month, all selected regions"><EChart option={total} height={360} /></Card>
      <Card title="By region"><EChart option={byRegion} height={420} /><Caption>{d.regions_caption}</Caption></Card>
      <div className="grid grid-cols-5 gap-4">
        <Card title="Predicted units by year" className="col-span-2">
          <DataTable table={d.yearly} height={320} pinFirst />
          <Caption>{d.yearly_caption}</Caption>
        </Card>
        <Card title="Seasonal shape by region (first full year)" className="col-span-3">
          {d.shape ? <><HeatTable heat={d.shape} /><Caption>{d.shape_caption}</Caption></> : <Caption>No full year in the prediction.</Caption>}
        </Card>
      </div>
      <SectionTitle>Region x category detail</SectionTitle>
      <DataTable table={d.detail} height={320} search pinFirst downloadHref={csv} downloadLabel="Download prediction (CSV)" />
      <SectionTitle>What the model has learned</SectionTitle>
      <Tabs tabs={Object.keys(DRIVER_TABS)} value={tab} onChange={(t) => setTab(t as keyof typeof DRIVER_TABS)} />
      <HeatTable heat={d.drivers[key]} />
      <Caption>{d.driver_captions[key]}</Caption>
      <Warning>{d.warning}</Warning>
      <Validation note={d.validation_note} />
      <SectionTitle>Written outlook</SectionTitle>
      <Card><MarkdownText text={d.outlook} /></Card>
      <ClaudeBrief id={d.brief_id} />
      <InfoBox>"Go deeper with Claude" comes to this app with the other AI features (migration phase 7).</InfoBox>
    </>
  );
}

function Validation({ note }: { note: string }) {
  const [run, setRun] = useState(false);
  const q = usePage<Validation>("/ml/validation", {}, { enabled: run, withFilters: false });
  return (
    <details className="rounded-xl border border-line bg-panel p-4">
      <summary className="cursor-pointer text-[0.92rem] font-medium">How accurate is it? (validation)</summary>
      <div className="mt-3 space-y-3">
        {!run ? (
          <button type="button" onClick={() => setRun(true)} className="rounded-md border border-line px-3 py-1.5 text-[0.84rem] hover:border-accent">
            Run the validation (about 10 s)
          </button>
        ) : q.data ? (
          <>
            <MarkdownText text="**Test 1: 4-week blocks held out across the year** (conditions inside the range the model has seen)" />
            <DataTable table={q.data.blocked} height={300} />
            <MarkdownText text={`**Test 2: the last 12 weeks held out** (${q.data.holdout}): the model must predict a monsoon it has never seen`} />
            <DataTable table={q.data.tail} height={300} />
            <MarkdownText text={note} />
          </>
        ) : <Spinner label="Cross-validating …" />}
      </div>
    </details>
  );
}

