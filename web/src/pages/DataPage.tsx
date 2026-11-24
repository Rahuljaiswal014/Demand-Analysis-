import { useQuery } from "@tanstack/react-query";
import { apiGet, downloadUrl } from "../api/client";
import type { Metric, Table } from "../api/hooks";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable, DownloadLink } from "../components/DataTable";
import { MarkdownText } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { InfoBox, Loadable } from "../components/States";
import { STREAMLIT_URL } from "../app/routes";

interface DataStatus {
  metrics: Metric[];
  blocks: string[];
  files: Table | null;
  files_caption: string;
  mapping: Table | null;
  mapping_caption: string;
  not_in_master_note: string | null;
  not_in_master: Table | null;
  reconciliation: Table;
  reconciliation_caption: string;
  lines_per_month: Table;
  weather: string;
  weather_missing: boolean;
}

export default function DataPage() {
  const q = useQuery({ queryKey: ["data-status"], queryFn: ({ signal }) => apiGet<DataStatus>("/data/status", undefined, signal) });
  return <Loadable query={q} label="Reading the store …">{(d) => <Body d={d} />}</Loadable>;
}

function Body({ d }: { d: DataStatus }) {
  return (
    <div className="space-y-4">
      <KpiRow metrics={d.metrics} />
      <Card>
        <div className="space-y-2 text-[0.9rem]">
          {d.blocks.map((b, i) => (
            <MarkdownText key={i} text={b} />
          ))}
        </div>
      </Card>
      {d.files && (
        <details className="rounded-xl border border-line bg-panel p-4">
          <summary className="cursor-pointer text-[0.92rem] font-medium">Marketplace report files</summary>
          <div className="mt-3">
            <DataTable table={d.files} height={520} />
            <Caption>{d.files_caption}</Caption>
          </div>
        </details>
      )}
      {d.mapping && (
        <details className="rounded-xl border border-line bg-panel p-4">
          <summary className="cursor-pointer text-[0.92rem] font-medium">How the marketplace SKUs were matched to products</summary>
          <div className="mt-3 space-y-3">
            <DataTable table={d.mapping} height={300} />
            <Caption>{d.mapping_caption}</Caption>
            {d.not_in_master && d.not_in_master_note && (
              <>
                <MarkdownText text={d.not_in_master_note} />
                <DataTable table={d.not_in_master} height={400} />
                <DownloadLink href={downloadUrl("/data/not-in-master.csv")} label="Download the full list (CSV)" />
              </>
            )}
          </div>
        </details>
      )}

      <SectionTitle>Reconciliation with the Excel workbook</SectionTitle>
      <DataTable table={d.reconciliation} height={600} pinFirst />
      <Caption>{d.reconciliation_caption}</Caption>

      <SectionTitle>Add a new report</SectionTitle>
      <InfoBox>
        Uploading a new report moves to this app in migration phase 8. Until then use the Data page of the Streamlit dashboard
        (<a className="text-accent underline" href={`${STREAMLIT_URL}/?page=Data`} target="_blank" rel="noreferrer">open it</a>), or drop the file
        into <code>data/raw/</code> and run <code>python -m demand.ingest</code>; this app picks up the new data by itself.
      </InfoBox>

      <SectionTitle>Lines per month and source file</SectionTitle>
      <DataTable table={d.lines_per_month} height={600} pinFirst />

      <SectionTitle>Weather coverage</SectionTitle>
      {d.weather_missing ? <InfoBox>{d.weather}</InfoBox> : <p className="text-[0.9rem]">{d.weather}</p>}
    </div>
  );
}
