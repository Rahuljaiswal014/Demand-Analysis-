import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { HeatTable, type Heat } from "../components/HeatTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { NumberField, Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { ClaudeBrief } from "../components/Claude";

interface Options { levels: string[]; regions: string[]; states: string[]; districts_by_state: Record<string, string[]> }
interface CalendarData extends MaybeEmpty {
  where: string;
  caption: string;
  actual: Table;
  predicted: Table;
  notes: string;
  monthly: LinesData;
  forecast_start: string | null;
  heat: Heat;
  heat_caption: string;
  key_points: string;
}

export default function Calendar() {
  const opts = useQuery({ queryKey: ["calendar-options"], queryFn: ({ signal }) => apiGet<Options>("/calendar/options", undefined, signal), staleTime: Infinity });
  const [level, setLevel] = usePageParam("place_level", "All India");
  const [placeParam, setPlace] = usePageParam("place", "");
  const [stPick, setStPick] = usePageParam("cal_state", "");
  const [show, setShow] = usePageParam("show", "Category");
  const [top, setTop] = usePageParam("top", "5");
  const o = opts.data;
  // the place picker follows the level, defaulting to the largest place (Streamlit's selectbox order)
  let place: string | null = null;
  let state = "";
  if (o) {
    if (level === "Region") place = o.regions.includes(placeParam) ? placeParam : o.regions[0];
    if (level === "State") place = o.states.includes(placeParam) ? placeParam : o.states[0];
    if (level === "District") {
      state = o.states.includes(stPick) ? stPick : o.states[0];
      const ds = o.districts_by_state[state] ?? [];
      place = ds.includes(placeParam) ? placeParam : ds[0] ?? null;
    }
  }
  const q = usePage<CalendarData>("/calendar", { place_level: level, place, show, top }, { enabled: !!o });
  const sel = (xs: string[]) => xs.map((v) => ({ value: v }));
  return (
    <div className="space-y-4">
      {o && (
        <div className="flex flex-wrap items-end gap-4">
          <Select label="Place" width={160} value={level} onChange={(v) => { setLevel(v); setPlace(null); }} options={sel(o.levels)} />
          {level === "District" && <Select label="State" value={state} onChange={(v) => { setStPick(v); setPlace(null); }} options={sel(o.states)} />}
          {level === "District" && <Select label="District" value={place ?? ""} onChange={setPlace} options={sel(o.districts_by_state[state] ?? [])} />}
          {(level === "Region" || level === "State") && (
            <Select label={level} value={place ?? ""} onChange={setPlace} options={sel(level === "Region" ? o.regions : o.states)} />
          )}
          <Select label="Show" width={140} value={show} onChange={setShow} options={sel(["Category", "SKU"])} />
          <NumberField label="Top" width={90} value={Number(top)} min={3} max={15} onChange={(v) => setTop(String(v))} />
        </div>
      )}
      <Loadable query={q} label="Reading actual and predicted months …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
          <>
            <Caption><MarkdownText text={d.caption} /></Caption>
            <SectionTitle>Actual: top sellers each month</SectionTitle>
            <DataTable table={d.actual} height={260} pinFirst />
            <SectionTitle>Predicted: expected top sellers each month</SectionTitle>
            <DataTable table={d.predicted} height={260} pinFirst />
            <Caption><MarkdownText text={d.notes} /></Caption>
            <Card title="Units per month">
              <Lines data={d.monthly} height={320} yName="Units / month" points markX={d.forecast_start} markLabel="predicted →" />
            </Card>
            <Card title="When each category runs hot or cold"><HeatTable heat={d.heat} /></Card>
            <Caption>{d.heat_caption}</Caption>
            <KeyPoints markdown={d.key_points} title="What to expect and when to order" />
            <ClaudeBrief id={d.brief_id} />
          </>
        )}
      </Loadable>
    </div>
  );
}
