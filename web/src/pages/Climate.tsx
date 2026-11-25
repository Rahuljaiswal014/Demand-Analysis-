import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { HeatTable, type Heat } from "../components/HeatTable";
import { KeyPoints } from "../components/KeyPoints";
import { Segmented, Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { ClaudeBrief } from "../components/Claude";

const DIMS = ["category", "curtain_type", "curtain_length"] as const;
const pretty = (s: string) => s.replace("_", " ").replace(/^./, (c) => c.toUpperCase());

interface ClimateData extends MaybeEmpty {
  info: string;
  seasonal: Heat;
  seasons: Heat;
  temperature: Heat | null;
  temperature_info: string | null;
  bands_caption: string;
  sensitivity: Table | null;
  sensitivity_caption: string | null;
  sensitivity_info: string | null;
  explorer_states: string[];
  explorer_groups: string[];
  key_points: string;
}
interface Explorer { units: LinesData; weather: LinesData | null }

export default function Climate() {
  const [group, setGroup] = usePageParam("group", "category");
  const q = usePage<ClimateData>("/climate", { group });
  return (
    <div className="space-y-4">
      <Loadable query={q} label="Reading season and weather effects …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
          <>
            <InfoBox>{d.info}</InfoBox>
            <Segmented label="Group" options={DIMS} value={group as (typeof DIMS)[number]} onChange={setGroup} format={pretty} />
            <Card title="Seasonal shape · units per day by month"><HeatTable heat={d.seasonal} /></Card>
            <div className="grid grid-cols-2 gap-4">
              <Card title="By Indian season"><HeatTable heat={d.seasons} /></Card>
              <Card title="Demand by temperature band">
                {d.temperature ? <HeatTable heat={d.temperature} /> : <InfoBox>{d.temperature_info}</InfoBox>}
              </Card>
            </div>
            <Caption>{d.bands_caption}</Caption>
            <SectionTitle>Weather sensitivity</SectionTitle>
            {d.sensitivity ? (
              <>
                <DataTable table={d.sensitivity} height={320} />
                <Caption>{d.sensitivity_caption}</Caption>
              </>
            ) : <InfoBox>{d.sensitivity_info}</InfoBox>}
            <SectionTitle>State explorer</SectionTitle>
            <StateExplorer d={d} group={group} />
            <KeyPoints markdown={d.key_points} />
            <ClaudeBrief id={d.brief_id} />
          </>
        )}
      </Loadable>
    </div>
  );
}

function StateExplorer({ d, group }: { d: ClimateData; group: string }) {
  const [st, setSt] = usePageParam("ex_state", d.explorer_states[0] ?? "");
  const [item, setItem] = usePageParam("ex_item", d.explorer_groups[0] ?? "");
  const state = d.explorer_states.includes(st) ? st : d.explorer_states[0];
  const grp = d.explorer_groups.includes(item) ? item : d.explorer_groups[0];
  const q = usePage<Explorer>("/climate/explorer", { state_pick: state, item: grp, group }, { enabled: !!state && !!grp });
  return (
    <div className="space-y-3">
      <div className="flex gap-4">
        <Select label="State" value={state} onChange={setSt} options={d.explorer_states.map((s) => ({ value: s }))} />
        <Select label={pretty(group)} value={grp} onChange={setItem} options={d.explorer_groups.map((s) => ({ value: s }))} />
      </div>
      {q.data ? (
        <div className="grid grid-cols-2 gap-4">
          <Card title={`${grp} units per week`}><Lines data={q.data.units} height={240} yName="Units / week" /></Card>
          {q.data.weather && (
            <Card title="Weather in the state" note="weekly mean of the daily maximum temperature, and weekly rain">
              <Lines data={{ x: q.data.weather.x, series: q.data.weather.series.map((s) => ({ ...s, color: s.name.startsWith("Max") ? "series7" : "series2" })) }}
                height={240} format={(v) => v.toFixed(1)} />
            </Card>
          )}
        </div>
      ) : <Spinner />}
    </div>
  );
}
