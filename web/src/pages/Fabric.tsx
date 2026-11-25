import { useEffect, useState, type ReactNode } from "react";
import clsx from "clsx";
import type { Metric, Table } from "../api/hooks";
import { downloadUrl, type Params } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable, DownloadLink } from "../components/DataTable";
import { HeatTable, type Heat } from "../components/HeatTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { MultiSelect } from "../components/MultiSelect";
import { Segmented, Select, Slider, Tabs, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { fmtInt } from "../lib/format";
import { ClaudeBrief } from "../components/Claude";

// Fabric consumption (app.py "Fabric consumption"): metres of each fabric code on every marketplace picked. Sales pages stay
// Amazon.in; this page also counts Flipkart, Myntra, the website, Ajio and Blinkit.

const ALL = "__all__";

interface Summary extends MaybeEmpty {
  marketplaces: string[];
  picked: string[];
  metrics: Metric[];
  caption: string;
  key_points: string;
  tabs: string[];
  months: string[];
}

/** The page's request parameters: the marketplace pick ("mkts", absent = all). */
type Mk = Params;

function useDownload() {
  const { filters } = useFilters();
  return (path: string, extra: Params) => downloadUrl(path, { ...filterParams(filters), ...extra });
}

export default function Fabric() {
  const [mkts, setMkts] = usePageParam("mkts", ALL);
  const [tab, setTab] = usePageParam("tab", "By fabric code");
  const mk: Mk = mkts === ALL ? {} : { mkts };
  const none = mkts === "";
  const q = usePage<Summary>("/fabric", mk, { enabled: !none });
  const meta = usePage<Summary>("/fabric", {}, { enabled: none });
  const all = (q.data ?? meta.data)?.marketplaces ?? [];
  const picked = mkts === ALL ? all : mkts.split(",").filter(Boolean);
  const toggle = (m: string) => {
    const next = picked.includes(m) ? picked.filter((x) => x !== m) : all.filter((x) => x === m || picked.includes(x));
    setMkts(next.length === all.length ? null : next.join(","));
  };
  return (
    <div className="space-y-4">
      {all.length > 1 && (
        <div>
          <div className="mb-1 text-[0.72rem] text-muted">Marketplaces</div>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Marketplaces">
            {all.map((m) => (
              <button key={m} type="button" aria-pressed={picked.includes(m)} onClick={() => toggle(m)}
                className={clsx("rounded-full border px-3 py-1 text-[0.82rem]",
                  picked.includes(m) ? "border-accent bg-accent text-white" : "border-line bg-panel text-ink-2 hover:border-accent")}>
                {m}
              </button>
            ))}
          </div>
          <Caption>Fabric is used whichever marketplace sells the product: pick the marketplaces to count. The sales pages stay Amazon.in.</Caption>
        </div>
      )}
      {none ? <InfoBox>Pick at least one marketplace.</InfoBox> : (
        <Loadable query={q} label="Working out fabric consumption …">
          {(d) => d.empty ? <InfoBox><MarkdownText text={d.message ?? ""} /></InfoBox> : (
            <>
              <KpiRow metrics={d.metrics} />
              <Caption><MarkdownText text={d.caption} /></Caption>
              <KeyPoints markdown={d.key_points} />
              <ClaudeBrief id={d.brief_id} />
              <Tabs tabs={d.tabs} value={d.tabs.includes(tab) ? tab : d.tabs[0]} onChange={(t) => setTab(t === "By fabric code" ? null : t)} />
              <TabBody tab={d.tabs.includes(tab) ? tab : d.tabs[0]} mk={mk} s={d} />
            </>
          )}
        </Loadable>
      )}
    </div>
  );
}

function TabBody({ tab, mk, s }: { tab: string; mk: Mk; s: Summary }) {
  switch (tab) {
    case "By fabric code": return <ByCode mk={mk} />;
    case "By marketplace": return <ByMarketplace mk={mk} />;
    case "By type & family": return <TypeFamily mk={mk} />;
    case "Over time": return <OverTime mk={mk} />;
    case "Requirement (next 12 weeks)": return <Requirement mk={mk} />;
    case "Long range (ML)": return <LongRange mk={mk} />;
    case "By place": return <ByPlace mk={mk} />;
    case "Coverage & sheet": return <Coverage mk={mk} />;
    case "SKUs without fabric data": return <Missing />;
    case "By month": return <ByMonth mk={mk} months={s.months} />;
    default: return null;
  }
}

/** Text box that reports its value after typing pauses (st.text_input applies on Enter or blur; this is gentler). */
function SearchBox({ label, value, onChange, placeholder, width = 220 }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string; width?: number;
}) {
  const [v, setV] = useState(value);
  useEffect(() => { setV(value); }, [value]);
  useEffect(() => {
    if (v === value) return;
    const t = setTimeout(() => onChange(v), 450);
    return () => clearTimeout(t);
  }, [v, value, onChange]);
  return (
    <label className="block" style={{ width }}>
      <div className="mb-0.5 text-[0.72rem] text-muted">{label}</div>
      <input value={v} onChange={(e) => setV(e.target.value)} placeholder={placeholder}
        className="w-full rounded-md border border-line bg-panel px-2.5 py-1.5 text-[0.84rem] outline-none focus:border-accent" />
    </label>
  );
}

function Toggle({ label, value, onChange, help }: { label: string; value: boolean; onChange: (v: boolean) => void; help?: string }) {
  return (
    <label className="flex items-center gap-2 pb-1.5 text-[0.84rem]" title={help}>
      <input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} className="accent-[var(--accent)]" />
      {label}
    </label>
  );
}

function Downloads({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap gap-2">{children}</div>;
}

// ------------------------------------------------------------------ By fabric code
interface ByCodeData { info: string | null; table: Table | null; codes: string[] }
interface LookupData { weekly: LinesData | null; products: Table | null; caption: string | null }

function ByCode({ mk }: { mk: Mk }) {
  const q = usePage<ByCodeData>("/fabric/by-code", mk);
  const [code, setCode] = usePageParam("code", "");
  return (
    <Loadable query={q}>
      {(d) => !d.table ? <InfoBox><MarkdownText text={d.info ?? ""} /></InfoBox> : (
        <div className="space-y-4">
          <Card title="Metres by fabric code" note="largest first; 4 wk growth compares the last 4 complete weeks with the 4 before">
            <DataTable table={d.table} height={420} search pinFirst />
          </Card>
          <SectionTitle>Look up one fabric code</SectionTitle>
          <Select label="Fabric code" value={d.codes.includes(code) ? code : d.codes[0]} onChange={setCode} options={d.codes.map((c) => ({ value: c }))} />
          <CodeLookup mk={mk} code={d.codes.includes(code) ? code : d.codes[0]} />
        </div>
      )}
    </Loadable>
  );
}

function CodeLookup({ mk, code }: { mk: Mk; code: string }) {
  const q = usePage<LookupData>("/fabric/code", { ...mk, code });
  return (
    <Loadable query={q}>
      {(d) => !d.weekly ? null : (
        <div className="grid grid-cols-5 gap-4">
          <Card title="Metres per week" className="col-span-3"><Lines data={d.weekly} height={260} /></Card>
          <Card title="Products using this fabric" className="col-span-2">
            {d.products && <DataTable table={d.products} height={260} pinFirst />}
          </Card>
          <div className="col-span-5"><Caption>{d.caption}</Caption></div>
        </div>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ By marketplace
interface ByMarketplaceData {
  summary: Table; summary_caption: string;
  per_marketplace: { marketplace: string; skus: number; units: number; metres: number; filename: string }[];
  all_filename: string; downloads_caption: string;
  items: { title: string; table: Table; note: string } | null;
  top_codes: Heat; type_mix: Heat; category_mix: Heat;
  months: Table; months_caption: string;
  codes: Table;
  mapping: Table | null; mapping_caption: string;
}

function ByMarketplace({ mk }: { mk: Mk }) {
  const q = usePage<ByMarketplaceData>("/fabric/by-marketplace", mk);
  const dl = useDownload();
  const csv = (which: string) => dl("/fabric/by-marketplace.csv", { ...mk, which });
  return (
    <Loadable query={q}>
      {(d) => (
        <div className="space-y-4">
          <Card title="Fabric by marketplace" note="metres with a fabric figure, units sold and how much of each marketplace the fabric figures cover">
            <DataTable table={d.summary} height={260} downloadHref={csv("summary")} downloadLabel="Download this table (CSV)" />
            <Caption>{d.summary_caption}</Caption>
          </Card>
          <Card title="Fabric by SKU, one file per marketplace">
            <Downloads>
              {d.per_marketplace.map((m) => (
                <DownloadLink key={m.marketplace} href={csv(m.marketplace)} label={`${m.marketplace} CSV`} />
              ))}
              <DownloadLink href={csv("all")} label="All, one file" />
            </Downloads>
            <div className="mt-2 text-[0.78rem] text-muted">
              {d.per_marketplace.map((m) => `${m.marketplace}: ${fmtInt(m.skus)} SKUs, ${fmtInt(m.units)} units, ${fmtInt(m.metres)} m`).join(" · ")}
            </div>
            <Caption><MarkdownText text={d.downloads_caption} /></Caption>
          </Card>
          {d.items && (
            <Card title={d.items.title}>
              <DataTable table={d.items.table} height={360} search pinFirst downloadHref={csv("items")} downloadLabel="Download the item table (CSV)" />
              <Caption><MarkdownText text={d.items.note} /></Caption>
            </Card>
          )}
          <div className="grid grid-cols-2 gap-4">
            <Card title="Top fabric codes by marketplace (metres)"><HeatTable heat={d.top_codes} maxHeight={560} /></Card>
            <div className="space-y-4">
              <Card title="Fabric type mix by marketplace (% of its metres)"><HeatTable heat={d.type_mix} /></Card>
              <Card title="Category mix by marketplace (% of its metres)"><HeatTable heat={d.category_mix} /></Card>
            </div>
          </div>
          <Card title="Metres by month and marketplace">
            <DataTable table={d.months} height={360} pinFirst />
            <Caption>{d.months_caption}</Caption>
          </Card>
          <Card title="Every fabric code by marketplace (metres)">
            <DataTable table={d.codes} height={420} search pinFirst downloadHref={csv("codes")} downloadLabel="Download fabric code x marketplace (CSV)" />
          </Card>
          {d.mapping && (
            <Card title="How the marketplace SKUs were matched">
              <DataTable table={d.mapping} height={240} downloadHref={csv("mapping")} downloadLabel="Download the matching summary (CSV)" />
              <Caption><MarkdownText text={d.mapping_caption} /></Caption>
            </Card>
          )}
        </div>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ By type & family
interface TypeFamilyData { by_type: Table; by_family: Table; by_product_type: Table }

function TypeFamily({ mk }: { mk: Mk }) {
  const q = usePage<TypeFamilyData>("/fabric/type-family", mk);
  return (
    <Loadable query={q}>
      {(d) => (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Card title="By fabric type"><DataTable table={d.by_type} height={300} pinFirst /></Card>
            <Card title="By fabric family"><DataTable table={d.by_family} height={300} pinFirst /></Card>
          </div>
          <Card title="By product type"><DataTable table={d.by_product_type} height={360} search pinFirst /></Card>
        </div>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ Over time
const SERIES = ["fabric_type", "fabric_family", "fabric_code"] as const;
const SERIES_LABEL: Record<string, string> = { fabric_type: "Fabric type", fabric_family: "Fabric family", fabric_code: "Fabric code" };

interface OverTimeData {
  lines: LinesData | null; table: Table;
  types?: string[]; families?: string[]; orders?: string[]; lines_note?: string; title?: string; note?: string; caption?: string;
}

function OverTime({ mk }: { mk: Mk }) {
  const [series, setSeries] = usePageParam("series", "fabric_type");
  const [types, setTypes] = useState<string[]>([]);
  const [families, setFamilies] = useState<string[]>([]);
  const [find, setFind] = useState("");
  const [order, setOrder] = useState("Total metres (high to low)");
  const [usedOnly, setUsedOnly] = useState(false);
  const codes = series === "fabric_code";
  const ctl: Params = codes ? { ftype: types, family: families, find, order, used_only: usedOnly } : {};
  const q = usePage<OverTimeData>("/fabric/over-time", { ...mk, series, ...ctl });
  const dl = useDownload();
  return (
    <div className="space-y-4">
      <Segmented label="Series" options={SERIES} value={series as (typeof SERIES)[number]} onChange={setSeries} format={(v) => SERIES_LABEL[v]} />
      <Loadable query={q}>
        {(d) => !codes ? (
          <>
            {d.lines && <Card title="Metres per week" note="the 8 largest"><Lines data={d.lines} height={380} yName="Metres / week" /></Card>}
            <Card title="Metres by month"><DataTable table={d.table} height={360} pinFirst /></Card>
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-end gap-3">
              <MultiSelect label="Fabric type" options={d.types ?? []} value={types} onChange={setTypes} placeholder="All types" />
              <MultiSelect label="Fabric family" options={d.families ?? []} value={families} onChange={setFamilies} placeholder="All families" />
              <SearchBox label="Search code or colour" value={find} onChange={setFind} placeholder="e.g. FAB-0030 or Beige" />
              <Select label="Order by" value={(d.orders ?? []).includes(order) ? order : (d.orders ?? [order])[0]} onChange={setOrder}
                options={(d.orders ?? []).map((o) => ({ value: o }))} width={240} />
              <Toggle label="Consumed only" value={usedOnly} onChange={setUsedOnly} help="Hide fabric codes with no consumption in this view." />
            </div>
            {d.lines && <Card title="Metres per week" note={d.lines_note}><Lines data={d.lines} height={360} yName="Metres / week" /></Card>}
            <Card title={d.title} note={d.note}>
              <DataTable table={d.table} height={560} search pinFirst downloadLabel="Download this table (CSV)"
                downloadHref={dl("/fabric/over-time.csv", { ...mk, ...ctl })} />
              <Caption>{d.caption}</Caption>
            </Card>
          </>
        )}
      </Loadable>
    </div>
  );
}

// ------------------------------------------------------------------ Requirement
interface RequirementData { info: string | null; metrics?: Metric[]; caption?: string; table: Table | null }

function Requirement({ mk }: { mk: Mk }) {
  const [horizon, setHorizon] = usePageParam("horizon", "12");
  const q = usePage<RequirementData>("/fabric/requirement", { ...mk, horizon });
  const dl = useDownload();
  return (
    <div className="space-y-4">
      <Slider label="Weeks ahead" value={Number(horizon)} min={4} max={16} onChange={(v) => setHorizon(String(v))} />
      <Loadable query={q} label="Forecasting fabric …">
        {(d) => !d.table ? <InfoBox>{d.info}</InfoBox> : (
          <>
            <KpiRow metrics={d.metrics ?? []} />
            <Card title="Fabric needed by code">
              <DataTable table={d.table} height={460} search pinFirst downloadLabel="Download requirement (CSV)"
                downloadHref={dl("/fabric/requirement.csv", { ...mk, horizon })} />
            </Card>
            <Caption>{d.caption}</Caption>
          </>
        )}
      </Loadable>
    </div>
  );
}

// ------------------------------------------------------------------ Long range
function LongRange({ mk }: { mk: Mk }) {
  const q = usePage<{ table: Table; caption: string }>("/fabric/long-range", mk);
  return (
    <Loadable query={q} label="Running the prediction model …">
      {(d) => (
        <Card title="Monthly fabric requirement to December 2027 (metres), largest 25 codes">
          <DataTable table={d.table} height={520} pinFirst />
          <Caption>{d.caption}</Caption>
        </Card>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ By place
const LEVELS = ["region", "state", "district"] as const;
interface ByPlaceData { no_place: string | null; info: string | null; table: Table | null; mix: Heat | null }

function ByPlace({ mk }: { mk: Mk }) {
  const [level, setLevel] = usePageParam("level", "region");
  const q = usePage<ByPlaceData>("/fabric/by-place", { ...mk, level });
  const name = level[0].toUpperCase() + level.slice(1);
  return (
    <div className="space-y-4">
      <Segmented label="Level" options={LEVELS} value={level as (typeof LEVELS)[number]} onChange={setLevel} format={(v) => v[0].toUpperCase() + v.slice(1)} />
      <Loadable query={q}>
        {(d) => (
          <>
            {d.no_place && <Caption>{d.no_place}</Caption>}
            {d.info ? <InfoBox>{d.info}</InfoBox> : (
              <div className="grid grid-cols-2 gap-4">
                <Card title={`Metres by ${level}`} note="the 15 largest">{d.table && <DataTable table={d.table} height={360} pinFirst />}</Card>
                <Card title={`Fabric type mix by ${level} (% of metres)`} note={`the 10 largest by ${name.toLowerCase()}`}>{d.mix && <HeatTable heat={d.mix} />}</Card>
              </div>
            )}
          </>
        )}
      </Loadable>
    </div>
  );
}

// ------------------------------------------------------------------ Coverage & sheet
interface CoverageData { coverage: Table; missing_title: string; missing: Table; caption: string }

function Coverage({ mk }: { mk: Mk }) {
  const q = usePage<CoverageData>("/fabric/coverage", mk);
  const dl = useDownload();
  return (
    <Loadable query={q}>
      {(d) => (
        <div className="space-y-4">
          <Card title="Units with a fabric figure, by category"><DataTable table={d.coverage} height={300} pinFirst /></Card>
          <Card title={d.missing_title} note="the first 300; the download has every product">
            <DataTable table={d.missing} height={420} search pinFirst downloadLabel="Download the full list (CSV)" downloadHref={dl("/fabric/coverage.csv", mk)} />
          </Card>
          <Caption>{d.caption}</Caption>
        </div>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ SKUs without fabric data
interface MissingData {
  metrics: Metric[]; by_category: Table; by_priority: Table; ranges: Table;
  categories: string[]; priorities: string[]; kinds: string[]; note: string; table: Table; caption: string;
}

function Missing() {
  const [cat, setCat] = useState<string[]>([]);
  const [priority, setPriority] = useState<string[]>([]);
  const [kind, setKind] = useState<string[]>([]);
  const [find, setFind] = useState("");
  const ctl: Params = { cat, priority, kind, find };
  const q = usePage<MissingData>("/fabric/missing", ctl);
  const dl = useDownload();
  return (
    <Loadable query={q}>
      {(d) => (
        <div className="space-y-4">
          <KpiRow metrics={d.metrics} />
          <div className="grid grid-cols-2 gap-4">
            <Card title="By category"><DataTable table={d.by_category} height={260} pinFirst /></Card>
            <Card title="Largest SKU ranges" note="units in the year"><DataTable table={d.ranges} height={260} pinFirst /></Card>
          </div>
          <Card title="By priority" note="SKUs by kind of fabric data, and units in the last 8 weeks"><DataTable table={d.by_priority} height={200} pinFirst /></Card>
          <div className="flex flex-wrap items-end gap-3">
            <MultiSelect label="Category" options={d.categories} value={cat} onChange={setCat} placeholder="All categories" />
            <MultiSelect label="Priority" options={d.priorities} value={priority} onChange={setPriority} placeholder="All priorities" />
            <MultiSelect label="Fabric data" options={d.kinds} value={kind} onChange={setKind} placeholder="Estimated and none" width={240} />
            <SearchBox label="Search SKU, range or ASIN" value={find} onChange={setFind} placeholder="e.g. HM162-173 or B0GG8RZDJ6" width={260} />
          </div>
          <Card title="SKUs without fabric data" note={d.note}>
            <DataTable table={d.table} height={480} search pinFirst />
            <div className="mt-2">
              <Downloads>
                <DownloadLink href={dl("/fabric/missing.csv", ctl)} label="Download this view (CSV)" />
                <DownloadLink href={dl("/fabric/missing.txt", ctl)} label="Download SKU names (TXT)" />
              </Downloads>
            </div>
          </Card>
          <Caption><MarkdownText text={d.caption} /></Caption>
        </div>
      )}
    </Loadable>
  );
}

// ------------------------------------------------------------------ By month
interface MonthData {
  info: string | null; name: string; tag: string; metrics: Metric[];
  by_marketplace: Table | null; by_code: Table; by_sku: Table; grid: Table;
}

function monthLabel(m: string) {
  if (m === "All months") return m;
  const [y, mo] = m.split("-").map(Number);
  return new Date(y, mo - 1, 1).toLocaleString("en-GB", { month: "long", year: "numeric" });
}

function ByMonth({ mk, months }: { mk: Mk; months: string[] }) {
  const [month, setMonth] = usePageParam("month", months[1] ?? months[0]);
  const q = usePage<MonthData>("/fabric/month", { ...mk, month });
  const dl = useDownload();
  const csv = (which: string) => dl("/fabric/month.csv", { ...mk, month, which });
  return (
    <div className="space-y-4">
      <Select label="Month" value={month} onChange={setMonth} options={months.map((m) => ({ value: m, label: monthLabel(m) }))} />
      <Loadable query={q}>
        {(d) => d.info ? <InfoBox>{d.info}</InfoBox> : (
          <>
            <KpiRow metrics={d.metrics} />
            {d.by_marketplace && (
              <Card title={`By marketplace · ${d.name}`} note="metres with a fabric figure per marketplace, and how much of each marketplace's units that covers">
                <DataTable table={d.by_marketplace} height={260} downloadHref={csv("marketplace")} downloadLabel="Download fabric code x marketplace (CSV)" />
              </Card>
            )}
            <div className="grid grid-cols-5 gap-4">
              <Card title={`By fabric code · ${d.name}`} note="metres = units sold × metres per unit from the sheet" className="col-span-2">
                <DataTable table={d.by_code} height={420} search pinFirst downloadHref={csv("code")} downloadLabel="Download by fabric code (CSV)" />
              </Card>
              <Card title={`By SKU · ${d.name}`} note="every SKU with a fabric figure, largest consumption first" className="col-span-3">
                <DataTable table={d.by_sku} height={420} search pinFirst downloadHref={csv("sku")} downloadLabel="Download by SKU (CSV)" />
              </Card>
            </div>
            <Card title="Every fabric code, month by month" note="metres per month across the whole history; sidebar place and category filters apply">
              <DataTable table={d.grid} height={520} search pinFirst downloadHref={csv("grid")} downloadLabel="Download (CSV)" />
            </Card>
          </>
        )}
      </Loadable>
    </div>
  );
}
