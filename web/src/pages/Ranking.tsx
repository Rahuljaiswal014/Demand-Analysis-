import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Caption, Card, SectionTitle } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { NumberField, Select, usePageParam, Warning } from "../components/Controls";
import { InfoBox, Loadable } from "../components/States";
import { ClaudeBrief } from "../components/Claude";

const ITEMS = ["SKU (aliases merged)", "SKU (raw, as in report)", "Design family", "Category"];
const CONTEXTS = ["Month", "Week", "Date", "Season", "Temperature band", "Rain"];
const SCOPES = ["All India", "Region", "State", "District"];
const RANK_BY = ["Units", "Over-index (lift)"];

interface RankingData extends MaybeEmpty {
  min_units: number;
  metric: string;
  warning: string | null;
  info?: string;
  nothing?: string;
  title?: string;
  extremes?: Table;
  extremes_caption?: string;
  cells?: string[];
  cell?: string;
  most?: Table;
  least?: Table;
  peaks?: Table;
  peaks_caption?: string;
}

export default function Ranking() {
  const [item, setItem] = usePageParam("item", ITEMS[0]);
  const [by, setBy] = usePageParam("by", "Month");
  const [within, setWithin] = usePageParam("within", "All India");
  const [rankBy, setRankBy] = usePageParam("rank_by", "Units");
  const [minUnits, setMinUnits] = usePageParam("min_units", "");
  const [n, setN] = usePageParam("n", "5");
  const [cell, setCell] = usePageParam("cell", "");
  const q = usePage<RankingData>("/ranking", { item, by, within, rank_by: by === "Date" ? "Units" : rankBy, min_units: minUnits || null, n, cell: cell || null });
  const opts = (xs: string[]) => xs.map((v) => ({ value: v }));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4">
        <Select label="Item" value={item} onChange={setItem} options={opts(ITEMS)} />
        <Select label="By" value={by} onChange={(v) => { setBy(v); setCell(null); }} options={opts(CONTEXTS)} />
        <Select label="Within" value={within} onChange={(v) => { setWithin(v); setCell(null); }} options={opts(SCOPES)}
          help="District comes from the PIN code. Pick a state in the filters first to keep the table readable." />
        <Select label="Rank by" value={by === "Date" ? "Units" : rankBy} onChange={setRankBy} options={opts(RANK_BY)}
          help="Units names the biggest sellers. Over-index shows what is distinctively strong or weak in that region / season / climate: 100 = sells there exactly as it does everywhere." />
        {q.data && !q.data.empty && (
          <NumberField label="Item must have sold at least (units, in selection)" width={300} value={q.data.min_units} min={1} max={5000} step={50}
            onChange={(v) => setMinUnits(String(v))} />
        )}
        <NumberField label="Show top / bottom" value={Number(n)} min={1} max={25} onChange={(v) => setN(String(v))} />
      </div>
      <Loadable query={q} label="Ranking …">
        {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
          <>
            {d.warning && <Warning>{d.warning}</Warning>}
            {d.info ? <InfoBox>{d.info}</InfoBox> : d.nothing ? <Warning>{d.nothing}</Warning> : (
              <>
                <SectionTitle>{d.title}</SectionTitle>
                <DataTable table={d.extremes!} height={380} search />
                <Caption>{d.extremes_caption}</Caption>
                <SectionTitle>Look inside one cell</SectionTitle>
                <Select label="Cell" width={420} value={d.cell!} onChange={setCell} options={opts(d.cells!)} />
                <div className="grid grid-cols-2 gap-4">
                  <Card title="Most ordered"><DataTable table={d.most!} height={300} /></Card>
                  <Card title="Least ordered"><DataTable table={d.least!} height={300} /></Card>
                </div>
                <SectionTitle>When and where each item peaks</SectionTitle>
                <DataTable table={d.peaks!} height={380} search />
                <Caption>{d.peaks_caption}</Caption>
                <ClaudeBrief id={d.brief_id} />
              </>
            )}
          </>
        )}
      </Loadable>
    </div>
  );
}
