import type { Table } from "../api/hooks";
import { usePage, type MaybeEmpty } from "../api/usePage";
import { Card } from "../components/Card";
import { DataTable } from "../components/DataTable";
import { KeyPoints, MarkdownText } from "../components/KeyPoints";
import { Segmented, Select, usePageParam } from "../components/Controls";
import { InfoBox, Loadable, Spinner } from "../components/States";
import { Lines, type LinesData } from "../charts/Lines";
import { ClaudeBrief } from "../components/Claude";

const STAGES = ["Launch", "Growth", "Mature", "Decline", "Dormant", "Sporadic"] as const;

interface LifecycleData extends MaybeEmpty {
  summary: Table;
  how: string;
  rows: Table;
  curve_options: { asin: string; title: string }[];
  key_points: string;
}

export default function Lifecycle() {
  const [stage, setStage] = usePageParam("stage", "Growth");
  const q = usePage<LifecycleData>("/lifecycle", { stage });
  return (
    <Loadable query={q} label="Classifying lifecycle stages …">
      {(d) => d.empty ? <InfoBox>{d.message}</InfoBox> : (
        <div className="space-y-4">
          <Card title="Products per stage" note="products, units and share of the last 4 weeks' units by stage">
            <DataTable table={d.summary} height={260} />
          </Card>
          <details className="rounded-xl border border-line bg-panel p-4">
            <summary className="cursor-pointer text-[0.92rem] font-medium">How stages are assigned</summary>
            <div className="mt-2 text-[0.88rem]"><MarkdownText text={d.how} /></div>
          </details>
          <Segmented label="Stage" options={STAGES} value={stage as (typeof STAGES)[number]} onChange={setStage} />
          <DataTable table={d.rows} height={360} search pinFirst />
          {d.curve_options.length > 0 && <Curve options={d.curve_options} />}
          <KeyPoints markdown={d.key_points} />
          <ClaudeBrief id={d.brief_id} />
        </div>
      )}
    </Loadable>
  );
}

function Curve({ options }: { options: { asin: string; title: string }[] }) {
  const [asin, setAsin] = usePageParam("curve", options[0].asin);
  const pick = options.some((o) => o.asin === asin) ? asin : options[0].asin;
  const q = usePage<LinesData>("/lifecycle/curve", { asin: pick }, { withFilters: false });
  return (
    <div className="space-y-3">
      <Select label="Sales curve" width={720} value={pick} onChange={setAsin}
        options={options.map((o) => ({ value: o.asin, label: `${o.asin} · ${o.title.slice(0, 90)}` }))} />
      {q.data ? <Card><Lines data={q.data} height={260} yName="Units / week" /></Card> : <Spinner />}
    </div>
  );
}
