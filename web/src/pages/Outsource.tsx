import type { Metric, Table } from "../api/hooks";
import { downloadUrl } from "../api/client";
import { filterParams, useFilters } from "../api/filters";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable, DownloadLink } from "../components/DataTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { KpiRow } from "../components/KpiCard";
import { Tabs, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { ClaudeBrief } from "../components/Claude";

// Outsourced stock (app.py "Outsourced stock"): finished goods bought in, measured against the product-level forecast.

const TABS = ["Stock health", "Reorder list", "Overstock & idle", "Ready vs virtual", "In-house vs outsourced", "Mapping & sheet"] as const;

interface OutsourceData extends MaybeEmpty {
  metrics: Metric[];
  caption: string;
  key_points: string;
  health: { status: Table; category: Table };
  reorder: { title: string; success: string | null; metrics: Metric[]; table: Table | null; caption: string };
  idle: { title: string; success: string | null; overstock: Table | null; idle: Table | null; table: Table | null; caption: string };
  ready_virtual: { relation: Table; dep_title: string; dep: Table; unl_title: string; unl: Table; caption: string };
  sourcing: { lines: LinesData; share: Table; months: Table; caption: string };
  mapping: {
    match: Table; classified: Table; loose_title: string; loose: Table | null; nos_title: string; nos: Table;
    both_title: string; both: Table | null; dis_title: string | null; dis: Table | null; unc_title: string; unc: Table; changes_title: string | null; changes: Table | null; caption: string;
  };
}

function Success({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-[var(--good,#2e7d32)]/40 bg-[var(--good,#2e7d32)]/10 px-4 py-3 text-[0.88rem]">{children}</div>;
}

export default function Outsource() {
  const q = usePage<OutsourceData>("/outsource");
  const [tab, setTab] = usePageParam("tab", TABS[0]);
  const { filters } = useFilters();
  const csv = (which: string) => downloadUrl(`/outsource/${which}.csv`, filterParams(filters));
  const current = (TABS as readonly string[]).includes(tab) ? tab : TABS[0];
  return (
    <Loadable query={q} label="Measuring stock against the forecast …">
      {(d) => d.empty ? <InfoBox><MarkdownText text={d.message ?? ""} /></InfoBox> : (
        <div className="space-y-4">
          <KpiRow metrics={d.metrics} />
          <Caption><MarkdownText text={d.caption} /></Caption>
          <KeyPoints markdown={d.key_points} />
          <ClaudeBrief id={d.brief_id} />
          <Tabs tabs={TABS} value={current} onChange={(t) => setTab(t === TABS[0] ? null : t)} />
          {current === "Stock health" && (
            <>
              <Card title="What each status holds" note="SKUs, stock and demand in each stock status">
                <DataTable table={d.health.status} height={300} pinFirst />
              </Card>
              <Card title="By category" note="available stock against the next 12 weeks' demand">
                <DataTable table={d.health.category} height={360} pinFirst />
              </Card>
            </>
          )}
          {current === "Reorder list" && (
            <>
              <SectionTitle>{d.reorder.title}</SectionTitle>
              {d.reorder.success ? <Success>{d.reorder.success}</Success> : (
                <>
                  <KpiRow metrics={d.reorder.metrics} />
                  {d.reorder.table && <DataTable table={d.reorder.table} height={460} search pinFirst downloadHref={csv("reorder")} downloadLabel="Download reorder list (CSV)" />}
                  <Caption><MarkdownText text={d.reorder.caption} /></Caption>
                </>
              )}
            </>
          )}
          {current === "Overstock & idle" && (
            <>
              <SectionTitle>{d.idle.title}</SectionTitle>
              {d.idle.success ? <Success>{d.idle.success}</Success> : (
                <>
                  <div className="grid grid-cols-2 gap-4">
                    <Card title="Overstock by category" note="units available in SKUs with more than 26 weeks of cover">
                      {d.idle.overstock ? <DataTable table={d.idle.overstock} height={220} pinFirst /> : <Caption>None.</Caption>}
                    </Card>
                    <Card title="Idle stock by category" note="units available in SKUs with no sales in the last 8 weeks">
                      {d.idle.idle ? <DataTable table={d.idle.idle} height={220} pinFirst /> : <Caption>None.</Caption>}
                    </Card>
                  </div>
                  {d.idle.table && <DataTable table={d.idle.table} height={460} search pinFirst />}
                  <Caption>{d.idle.caption}</Caption>
                </>
              )}
            </>
          )}
          {current === "Ready vs virtual" && (
            <>
              <Card title="How the two columns relate" note="stock and demand in each group">
                <DataTable table={d.ready_virtual.relation} height={260} pinFirst />
              </Card>
              <SectionTitle>{d.ready_virtual.dep_title}</SectionTitle>
              <DataTable table={d.ready_virtual.dep} height={380} search pinFirst />
              <SectionTitle>{d.ready_virtual.unl_title}</SectionTitle>
              <DataTable table={d.ready_virtual.unl} height={320} search pinFirst />
              <Caption><MarkdownText text={d.ready_virtual.caption} /></Caption>
            </>
          )}
          {current === "In-house vs outsourced" && (
            <>
              <Card title="Units per week by sourcing"><Lines data={d.sourcing.lines} height={340} yName="Units / week" /></Card>
              <Card title="Units by category and sourcing" note="categories with no outsourced units are made in-house">
                <DataTable table={d.sourcing.share} height={420} pinFirst />
              </Card>
              <Card title="Units by month"><DataTable table={d.sourcing.months} height={220} pinFirst /></Card>
              <Caption><MarkdownText text={d.sourcing.caption} /></Caption>
            </>
          )}
          {current === "Mapping & sheet" && (
            <>
              <div className="grid grid-cols-2 gap-4">
                <Card title="How sheet SKUs were tied to listings"><DataTable table={d.mapping.match} height={200} pinFirst /></Card>
                <Card title="How products were classified"><DataTable table={d.mapping.classified} height={300} pinFirst /></Card>
              </div>
              {d.mapping.loose && <><SectionTitle>{d.mapping.loose_title}</SectionTitle><DataTable table={d.mapping.loose} height={260} search pinFirst /></>}
              <SectionTitle>{d.mapping.nos_title}</SectionTitle>
              <DataTable table={d.mapping.nos} height={260} search pinFirst />
              {d.mapping.dis && <><SectionTitle>{d.mapping.dis_title}</SectionTitle><DataTable table={d.mapping.dis} height={220} search pinFirst /></>}
              {d.mapping.both && <><SectionTitle>{d.mapping.both_title}</SectionTitle><DataTable table={d.mapping.both} height={140} pinFirst /></>}
              <SectionTitle>{d.mapping.unc_title}</SectionTitle>
              <DataTable table={d.mapping.unc} height={260} search pinFirst />
              {d.mapping.changes && <><SectionTitle>{d.mapping.changes_title}</SectionTitle><DataTable table={d.mapping.changes} height={300} search pinFirst /></>}
              <div><DownloadLink href={csv("stock")} label="Download the full stock table (CSV)" /></div>
              <Caption><MarkdownText text={d.mapping.caption} /></Caption>
            </>
          )}
        </div>
      )}
    </Loadable>
  );
}
