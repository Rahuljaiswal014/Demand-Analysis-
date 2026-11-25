import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { HeatTable, type Heat } from "../components/HeatTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { Segmented, Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { ClaudeBrief } from "../components/Claude";

const DIMS = ["category", "curtain_type", "curtain_length"] as const;
const pretty = (s: string) => s.replace("_", " ").replace(/^./, (c) => c.toUpperCase());

interface GeoData extends MaybeEmpty {
  states_table: Table;
  cities: Table;
  state_options: string[];
  state: string | null;
  districts: Table | null;
  district_heat: Heat | null;
  district_heat_title: string | null;
  district_caption: string;
  index_heat: Heat;
  index_caption: string;
  key_points: string;
}

export default function Geography() {
  const [statePick, setStatePick] = usePageParam("state_pick", "");
  const [compare, setCompare] = usePageParam("compare", "category");
  const q = usePage<GeoData>("/geography", { state_pick: statePick || null, compare });
  return (
    <Loadable query={q} label="Mapping demand …">
      {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
        <div className="space-y-4">
          <div className="grid grid-cols-3 gap-4">
            <Card title="State table" className="col-span-2"><DataTable table={d.states_table} height={420} pinFirst /></Card>
            <Card title="Top cities"><DataTable table={d.cities} height={420} /></Card>
          </div>

          <SectionTitle>Districts</SectionTitle>
          {d.state && (
            <Select label="State" value={d.state} onChange={setStatePick} options={d.state_options.map((s) => ({ value: s }))} />
          )}
          {d.districts && <DataTable table={d.districts} height={380} pinFirst />}
          {d.district_heat && (
            <Card title={<MarkdownText text={d.district_heat_title ?? ""} />}><HeatTable heat={d.district_heat} /></Card>
          )}
          <Caption>{d.district_caption}</Caption>

          <SectionTitle>What each state over- and under-buys</SectionTitle>
          <Segmented label="Compare by" options={DIMS} value={compare as (typeof DIMS)[number]} onChange={setCompare} format={pretty} />
          <HeatTable heat={d.index_heat} />
          <Caption>{d.index_caption}</Caption>
          <KeyPoints markdown={d.key_points} />
          <ClaudeBrief id={d.brief_id} />
        </div>
      )}
    </Loadable>
  );
}
