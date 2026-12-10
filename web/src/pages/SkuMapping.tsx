import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet, downloadUrl } from "../api/client";
import type { Metric, Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable, DownloadLink } from "../components/DataTable";
import { MarkdownText } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { Tabs, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";

// SKU mapping: the universal SKU master as the tool uses it (api/services/sku_mapping.py). Covers all data loaded, not the filter bar.

interface Check { title: string; note: string; table: Table | null; csv: string | null }

interface MappingData extends MaybeEmpty {
  metrics: Metric[];
  caption: string;
  tabs: string[];
  universal: Table;
  not_on_master_title: string;
  not_on_master: Table;
  not_on_master_note: string;
  checks: Check[];
}

interface Match { universal_sku: string; facts: Record<string, string | null>; listings: Table; products: Table }
interface LookupData { empty?: boolean; matches: Match[]; exact: boolean; total: number; message: string | null; unmapped: Table | null }

const current = (tabs: string[], tab: string) => (tabs.includes(tab) ? tab : tabs[0]);
const csv = (which: string) => downloadUrl(`/sku-mapping/${which}.csv`);

export default function SkuMapping() {
  const q = usePage<MappingData>("/sku-mapping", {}, { withFilters: false });
  const [tab, setTab] = usePageParam("tab", "All universal SKUs");
  return (
    <Loadable query={q} label="Reading the SKU master …">
      {(d) => d.empty ? <InfoBox><MarkdownText text={d.message ?? ""} /></InfoBox> : (
        <div className="space-y-4">
          <KpiRow metrics={d.metrics} />
          <Caption><MarkdownText text={d.caption} /></Caption>
          <Lookup />
          <Tabs tabs={d.tabs} value={current(d.tabs, tab)} onChange={(t) => setTab(t === d.tabs[0] ? null : t)} />
          {current(d.tabs, tab) === d.tabs[0] && (
            <DataTable table={d.universal} height={560} search pinFirst downloadHref={csv("universal")} downloadLabel="Download all universal SKUs (CSV)"
              caption="One row per universal SKU, best seller first: the master's facts, units sold through any of its names, how the tool gets its fabric figure, and its ID on each marketplace. Search finds any SKU or ID." />
          )}
          {current(d.tabs, tab) === d.tabs[1] && (
            <>
              <SectionTitle note={d.not_on_master_note}>{d.not_on_master_title}</SectionTitle>
              {d.not_on_master.rows.length ? (
                <DataTable table={d.not_on_master} height={520} search pinFirst downloadHref={csv("not-on-master")} downloadLabel="Download (CSV)" />
              ) : <Caption>Every product that sells is on the SKU master.</Caption>}
            </>
          )}
          {current(d.tabs, tab) === d.tabs[2] && d.checks.map((c) => (
            <Card key={c.title} title={c.title}>
              <div className="space-y-2">
                <Caption>{c.note}</Caption>
                {c.table && <DataTable table={c.table} height={Math.min(80 + c.table.rows.length * 30, 420)} search={c.table.rows.length > 10} pinFirst
                  downloadHref={c.csv ? csv(c.csv) : undefined} />}
              </div>
            </Card>
          ))}
        </div>
      )}
    </Loadable>
  );
}

function Lookup() {
  const [text, setText] = useState("");
  const [asked, setAsked] = useState("");
  const q = useQuery({
    queryKey: ["sku-lookup", asked],
    queryFn: ({ signal }) => apiGet<LookupData>("/sku-mapping/lookup", { q: asked }, signal),
    enabled: asked.length > 0,
  });
  return (
    <Card title="Look up a SKU or marketplace ID" note="any Amazon, Flipkart, website or Nykaa SKU, Myntra style ID, Blinkit ID or Ajio JioCode">
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setAsked(text.trim()); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. HMCR_017-7FT or 20199498" maxLength={80}
          className="w-80 rounded-md border border-line bg-panel px-2.5 py-1.5 text-[0.88rem] outline-none focus:border-accent" />
        <button type="submit" className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.86rem] hover:border-accent">Find</button>
        {asked && <button type="button" onClick={() => { setAsked(""); setText(""); }} className="px-2 text-[0.84rem] text-muted hover:text-ink">Clear</button>}
      </form>
      {asked && (
        <div className="mt-3">
          <Loadable query={q} label="Looking up …">
            {(r) => <LookupResult r={r} />}
          </Loadable>
        </div>
      )}
    </Card>
  );
}

function LookupResult({ r }: { r: LookupData }) {
  if (r.empty) return <Caption><MarkdownText text={r.message ?? ""} /></Caption>;
  return (
    <div className="space-y-4">
      {r.message && <Caption>{r.message}</Caption>}
      {r.unmapped && <DataTable table={r.unmapped} height={220} pinFirst />}
      {r.matches.length > 0 && (
        <Caption>
          {r.exact ? "Exact match" : "Names containing that text"}: {r.total} universal SKU{r.total === 1 ? "" : "s"}{r.total > r.matches.length ? `, first ${r.matches.length} shown` : ""}.
        </Caption>
      )}
      {r.matches.map((m) => (
        <div key={m.universal_sku} className="rounded-lg border border-line p-3">
          <div className="mb-2 text-[0.98rem] font-semibold">{m.universal_sku}</div>
          <dl className="mb-3 grid grid-cols-4 gap-x-4 gap-y-1 text-[0.84rem]">
            {Object.entries(m.facts).map(([k, v]) => (
              <div key={k}><dt className="text-muted">{k}</dt><dd>{v ?? "—"}</dd></div>
            ))}
          </dl>
          <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-3">
            <div>
              <div className="mb-1 text-[0.82rem] text-muted">Names and IDs that point here</div>
              <DataTable table={m.listings} height={Math.min(60 + m.listings.rows.length * 30, 260)} />
            </div>
            <div>
              <div className="mb-1 text-[0.82rem] text-muted">What the tool sells under it (all marketplaces, all data)</div>
              {m.products.rows.length ? <DataTable table={m.products} height={Math.min(60 + m.products.rows.length * 30, 260)} pinFirst />
                : <Caption>No sales under any of its names in the data loaded.</Caption>}
            </div>
          </div>
        </div>
      ))}
      {r.matches.length > 0 && <div><DownloadLink href={csv("universal")} label="Download the full map (CSV)" /></div>}
    </div>
  );
}
