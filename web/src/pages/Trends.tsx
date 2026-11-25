import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { KeyPoints } from "../components/KeyPoints";
import { Segmented, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { ClaudeBrief } from "../components/Claude";

const DIMS = ["category", "region", "curtain_type", "curtain_length"] as const;
const SCALES = ["Indexed (own average = 100)", "Units per week"] as const;
const pretty = (s: string) => s.replace("_", " ").replace(/^./, (c) => c.toUpperCase());

interface TrendsData extends MaybeEmpty {
  weekly: LinesData;
  caption: string;
  weekday: Table;
  trend_weeks: number;
  direction: Table;
  events: Table | null;
  key_points: string;
}

export default function Trends() {
  const [by, setBy] = usePageParam("by", "category");
  const [scale, setScale] = usePageParam("scale", SCALES[0]);
  const indexed = scale !== "Units per week";
  const q = usePage<TrendsData>("/trends", { by, indexed });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4">
        <Segmented label="Break down by" options={DIMS} value={by as (typeof DIMS)[number]} onChange={setBy} format={pretty} />
        <Segmented label="Scale" options={SCALES} value={scale as (typeof SCALES)[number]} onChange={setScale} />
      </div>
      <Loadable query={q} label="Reading the weekly trend …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
          <>
            <Card>
              <Lines data={d.weekly} height={400} yName={indexed ? "Index" : "Units / week"} />
              <Caption>{d.caption}</Caption>
            </Card>
            <div className="grid grid-cols-3 gap-4">
              <Card title="Day-of-week pattern" note="index: an average day = 100"><DataTable table={d.weekday} height={300} /></Card>
              <Card title={`Direction over the last ${d.trend_weeks} weeks`} className="col-span-2"><DataTable table={d.direction} height={300} /></Card>
            </div>
            <SectionTitle>Detected demand events</SectionTitle>
            {d.events ? <DataTable table={d.events} height={360} /> : <InfoBox>No spikes or slumps in this selection.</InfoBox>}
            <KeyPoints markdown={d.key_points} />
            <ClaudeBrief id={d.brief_id} />
          </>
        )}
      </Loadable>
    </div>
  );
}
