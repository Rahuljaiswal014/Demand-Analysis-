import { useMemo } from "react";
import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { MarkdownText } from "../components/KeyPoints";
import { Segmented, Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";
import { EChart } from "../charts/EChart";
import { Lines, type LinesData } from "../charts/Lines";
import { useTheme } from "../lib/theme";

const LEVELS = ["Product (ASIN)", "Design family", "Category", "Curtain type", "Curtain length", "Pack size"] as const;
type Level = (typeof LEVELS)[number];

interface ProductsData extends MaybeEmpty {
  table: Table;
  pareto: { rank: number[]; cum_share_pct: number[] };
  pareto_caption: string;
  trend_weeks: number;
  movers: Table | null;
  products: { asin: string; title: string }[];
}
interface Drill { weekly: LinesData; states: Table; caption: string | null }

export default function Products() {
  const [level, setLevel] = usePageParam("level", "Product (ASIN)");
  const q = usePage<ProductsData>("/products", { level });
  return (
    <div className="space-y-4">
      <Segmented label="Level" options={LEVELS} value={level as Level} onChange={setLevel} />
      <Loadable query={q} label="Ranking products …">
        {(d) => (d.empty ? <InfoBox>{d.message}</InfoBox> : <Body d={d} />)}
      </Loadable>
    </div>
  );
}

function Body({ d }: { d: ProductsData }) {
  const { palette } = useTheme();
  const pareto = useMemo(() => ({
    tooltip: { trigger: "axis", formatter: (p: { value: [number, number] }[]) => `Top ${p[0].value[0].toLocaleString("en-US")} products: ${p[0].value[1].toFixed(1)}% of units` },
    grid: { left: 8, right: 16, top: 24, bottom: 24, containLabel: true },
    xAxis: { type: "value", name: "Products ranked by units", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: palette.muted } },
    yAxis: { type: "value", max: 100, name: "Cumulative % of units", nameTextStyle: { color: palette.muted, align: "left" } },
    series: [{ type: "line", showSymbol: false, data: d.pareto.rank.map((r, i) => [r, d.pareto.cum_share_pct[i]]), lineStyle: { width: 2, color: palette.series[0] },
      itemStyle: { color: palette.series[0] },
      markLine: { silent: true, symbol: "none", lineStyle: { color: palette.axis, type: "dotted" }, label: { show: false }, data: [{ yAxis: 80 }] } }],
  }), [d.pareto, palette]);
  return (
    <>
      <DataTable table={d.table} height={380} search />
      <div className="grid grid-cols-2 gap-4">
        <Card title="Concentration">
          <EChart option={pareto} height={300} />
          <Caption><MarkdownText text={d.pareto_caption} /></Caption>
        </Card>
        <Card title={`Movers · last ${d.trend_weeks} weeks`}>
          {d.movers ? <DataTable table={d.movers} height={300} /> : <InfoBox>Select at least 8 complete weeks to see movers.</InfoBox>}
        </Card>
      </div>
      <SectionTitle>Product drill-down</SectionTitle>
      <DrillDown products={d.products} />
    </>
  );
}

function DrillDown({ products }: { products: { asin: string; title: string }[] }) {
  const [asin, setAsin] = usePageParam("asin", products[0]?.asin ?? "");
  const pick = products.some((p) => p.asin === asin) ? asin : products[0]?.asin;
  const q = usePage<Drill>("/products/drill", { asin: pick }, { enabled: !!pick });
  if (!pick) return null;
  return (
    <div className="space-y-3">
      <Select label="Product" width={720} value={pick} onChange={setAsin}
        options={products.map((p) => ({ value: p.asin, label: `${p.asin} · ${p.title.slice(0, 90)}` }))} />
      {q.data ? (
        <>
          <div className="grid grid-cols-3 gap-4">
            <Card className="col-span-2"><Lines data={q.data.weekly} height={280} yName="Units / week" /></Card>
            <Card title="Top states"><DataTable table={q.data.states} height={280} /></Card>
          </div>
          {q.data.caption && <Caption><MarkdownText text={q.data.caption} /></Caption>}
        </>
      ) : <Spinner />}
    </div>
  );
}
