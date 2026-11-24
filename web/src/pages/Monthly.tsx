import type { Metric, Table } from "../api/hooks";
import { downloadUrl } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import { usePage } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable, DownloadLink } from "../components/DataTable";
import { KpiRow } from "../components/KpiCard";
import { Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { fmtInt } from "../lib/format";

// Monthly reports (app.py "Monthly reports"): one month (or all months) of every dataset, to read on screen or download.
// The month picker replaces the sidebar period; place, category and sourcing filters apply.

interface MonthData {
  info: string | null; name: string; tag: string; metrics: Metric[];
  by_marketplace: Table | null; by_code: Table; by_sku: Table; grid: Table;
}

interface MonthlyData {
  month: string; months: string[]; name: string; tag: string;
  metrics: Metric[]; intro: string;
  datasets: { name: string; rows: number; columns: number }[];
  dataset: string; table: Table; head_note: string | null;
  csv_name: string; workbook_name: string; workbook_help: string; datasets_caption: string;
  fabric: MonthData;
}

function monthLabel(m: string) {
  if (m === "All months") return m;
  const [y, mo] = m.split("-").map(Number);
  return new Date(y, mo - 1, 1).toLocaleString("en-GB", { month: "long", year: "numeric" });
}

export default function Monthly() {
  const [month, setMonth] = usePageParam("month", "");
  const [dataset, setDataset] = usePageParam("dataset", "");
  const q = usePage<MonthlyData>("/monthly", { month: month || null, dataset: dataset || null });
  const { filters } = useFilters();
  const dl = (path: string, extra: Record<string, string>) => downloadUrl(path, { ...filterParams(filters), ...extra });
  return (
    <Loadable query={q} label="Putting the month together …">
      {(d) => {
        const info = d.datasets.find((x) => x.name === d.dataset);
        const fb = d.fabric;
        const fcsv = (which: string) => dl("/fabric/month.csv", { month: d.month, which });
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap items-end gap-5">
              <Select label="Month" value={d.month} onChange={(v) => setMonth(v === d.months[1] ? null : v)}
                options={d.months.map((m) => ({ value: m, label: monthLabel(m) }))} />
              <div className="max-w-3xl pb-1"><Caption>{d.intro}</Caption></div>
            </div>
            <KpiRow metrics={d.metrics} />

            <SectionTitle>Download centre</SectionTitle>
            <Card>
              <div className="flex flex-wrap items-end gap-4">
                <Select label="Dataset" value={d.dataset} width={340} onChange={(v) => setDataset(v === d.datasets[0].name ? null : v)}
                  options={d.datasets.map((x) => ({ value: x.name }))} />
                {info && <div className="pb-2 text-[0.8rem] text-muted">{fmtInt(info.rows)} rows · {info.columns} columns</div>}
              </div>
              <div className="mt-3"><DataTable table={d.table} height={380} search pinFirst /></div>
              {d.head_note && <Caption>{d.head_note}</Caption>}
              <div className="mt-3 flex flex-wrap gap-2">
                <DownloadLink href={dl("/monthly/dataset.csv", { month: d.month, dataset: d.dataset })} label={`Download ${d.dataset} (CSV)`} />
                <span title={d.workbook_help}>
                  <DownloadLink href={dl("/monthly/workbook.xlsx", { month: d.month })} label={`Download everything for ${d.name} (Excel)`} />
                </span>
              </div>
              <Caption>{d.datasets_caption}</Caption>
            </Card>

            <SectionTitle>Fabric consumption</SectionTitle>
            {fb.info ? <InfoBox>{fb.info}</InfoBox> : (
              <>
                <KpiRow metrics={fb.metrics} />
                {fb.by_marketplace && (
                  <Card title={`By marketplace · ${fb.name}`} note="metres with a fabric figure per marketplace, and how much of each marketplace's units that covers">
                    <DataTable table={fb.by_marketplace} height={260} downloadHref={fcsv("marketplace")} downloadLabel="Download fabric code x marketplace (CSV)" />
                  </Card>
                )}
                <div className="grid grid-cols-5 gap-4">
                  <Card title={`By fabric code · ${fb.name}`} note="metres = units sold × metres per unit from the sheet" className="col-span-2">
                    <DataTable table={fb.by_code} height={420} search pinFirst downloadHref={fcsv("code")} downloadLabel="Download by fabric code (CSV)" />
                  </Card>
                  <Card title={`By SKU · ${fb.name}`} note="every SKU with a fabric figure, largest consumption first" className="col-span-3">
                    <DataTable table={fb.by_sku} height={420} search pinFirst downloadHref={fcsv("sku")} downloadLabel="Download by SKU (CSV)" />
                  </Card>
                </div>
                <Card title="Every fabric code, month by month" note="metres per month across the whole history; sidebar place and category filters apply">
                  <DataTable table={fb.grid} height={520} search pinFirst downloadHref={fcsv("grid")} downloadLabel="Download (CSV)" />
                </Card>
              </>
            )}
          </div>
        );
      }}
    </Loadable>
  );
}
