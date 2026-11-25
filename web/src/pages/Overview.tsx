import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import { useMeta, type Metric } from "../api/hooks";
import { Caption, Card } from "../components/Card";
import { KeyPoints } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { InfoBox, Loadable } from "../components/States";
import { EChart } from "../charts/EChart";
import { HBar } from "../charts/HBar";
import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";
import { ClaudeBrief } from "../components/Claude";

interface Series { labels: string[]; units: number[] }
interface OverviewData {
  brief_id?: string;
  empty: boolean;
  message?: string;
  metrics: Metric[];
  daily: { dates: string[]; units: number[]; avg7: (number | null)[] };
  spikes: { start: string; end: string }[];
  events: { date: string; event: string }[];
  caption: string;
  by_category: Series;
  by_region: Series;
  key_points: string;
}

export default function Overview() {
  const { filters } = useFilters();
  const params = filterParams(filters);
  const q = useQuery({ queryKey: ["overview", params], queryFn: ({ signal }) => apiGet<OverviewData>("/overview", params, signal) });
  return (
    <Loadable query={q} label="Computing the overview …">
      {(d) => (d.empty ? <InfoBox>{d.message}</InfoBox> : <OverviewBody d={d} />)}
    </Loadable>
  );
}

function OverviewBody({ d }: { d: OverviewData }) {
  const meta = useMeta();
  const { palette } = useTheme();
  // categories keep their colour whatever their rank in the selection (app.py CAT_COLOR: overall order, first 7 coloured)
  const catColors = useMemo(() => {
    const order = meta.data?.categories ?? [];
    return d.by_category.labels.map((c) => {
      const i = order.indexOf(c);
      return i >= 0 && i < 7 ? palette.series[i] : palette.muted;
    });
  }, [d.by_category.labels, meta.data, palette]);

  const daily = useMemo(() => ({
    tooltip: { trigger: "axis", valueFormatter: (v: number) => (v == null ? "" : fmtInt(v)) },
    legend: { data: ["Daily units", "7-day average"] },
    grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    xAxis: { type: "time" },
    yAxis: { type: "value", name: "Units / day", nameTextStyle: { color: palette.muted } },
    series: [
      {
        name: "Daily units", type: "line", showSymbol: false, data: d.daily.dates.map((x, i) => [x, d.daily.units[i]]),
        lineStyle: { width: 1, color: palette.muted, opacity: 0.55 }, itemStyle: { color: palette.muted },
        // detected demand spikes as shaded bands; festival dates as dotted lines with their names
        markArea: { silent: true, itemStyle: { color: palette.series[3], opacity: 0.16 },
          data: d.spikes.map((s) => [{ xAxis: shift(s.start, -0.5) }, { xAxis: shift(s.end, 0.5) }]) },
        markLine: { silent: true, symbol: "none", lineStyle: { color: palette.axis, type: "dotted", width: 1 },
          label: { show: true, position: "insideEndTop", color: palette.muted, fontSize: 10, formatter: (p: { name: string }) => p.name },
          data: d.events.map((e) => ({ xAxis: e.date, name: e.event })) },
      },
      { name: "7-day average", type: "line", showSymbol: false, data: d.daily.dates.map((x, i) => [x, d.daily.avg7[i]]),
        lineStyle: { width: 2.5, color: palette.series[0] }, itemStyle: { color: palette.series[0] } },
    ],
  }), [d, palette]);

  const barHeight = Math.max(200, 28 * d.by_category.labels.length + 44);
  return (
    <div className="space-y-4">
      <KpiRow metrics={d.metrics} />
      <Card title="Units per day">
        <EChart option={daily} height={380} />
        <Caption>{d.caption}</Caption>
      </Card>
      <div className="grid grid-cols-2 gap-4">
        <Card title="Units by category">
          <HBar labels={d.by_category.labels} values={d.by_category.units} colors={catColors} height={barHeight} />
        </Card>
        <Card title="Units by region">
          <HBar labels={d.by_region.labels} values={d.by_region.units} height={barHeight} />
        </Card>
      </div>
      <KeyPoints markdown={d.key_points} />
      <ClaudeBrief id={d.brief_id} />
    </div>
  );
}

/** A date moved by a fraction of a day (spike bands extend half a day each side, as in Streamlit). */
function shift(day: string, days: number): number {
  return new Date(`${day}T00:00:00`).getTime() + days * 86_400_000;
}
