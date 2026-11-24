import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";

export interface Heat {
  rows: string[];
  cols: string[];
  values: (number | null)[][];
  mid: number | null;
  range: [number, number] | null;
  format: string;
}

/**
 * A matrix as a colour-shaded table: it replaces app.py's heatmaps with the same scale (diverging blue - neutral - red around
 * the midpoint, e.g. 100 for an index; otherwise a sequential blue ramp), while every value stays readable and copyable.
 */
export function HeatTable({ heat, maxHeight = 520 }: { heat: Heat; maxHeight?: number }) {
  const { palette, mode } = useTheme();
  const all = heat.values.flat().filter((v): v is number => v !== null);
  const lo = heat.range ? heat.range[0] : Math.min(...all, 0);
  const hi = heat.range ? heat.range[1] : Math.max(...all, 1);
  const color = (v: number | null) => {
    if (v === null) return "transparent";
    if (heat.mid !== null) {
      const m = heat.mid;
      const t = v >= m ? Math.min(1, (v - m) / Math.max(hi - m, 1e-9)) : -Math.min(1, (m - v) / Math.max(m - lo, 1e-9));
      return t >= 0 ? mix(palette.mid, palette.series[7], t) : mix(palette.mid, palette.series[0], -t);
    }
    const t = Math.min(1, Math.max(0, (v - lo) / Math.max(hi - lo, 1e-9)));
    const seq = palette.seq;
    const pos = t * (seq.length - 1);
    const i = Math.min(seq.length - 2, Math.floor(pos));
    return mix(seq[i], seq[i + 1], pos - i);
  };
  const strong = (v: number | null) => {
    if (v === null) return false;
    if (heat.mid !== null) return Math.abs(v - heat.mid) > 0.55 * Math.max(hi - heat.mid, heat.mid - lo);
    return mode === "light" ? (v - lo) / Math.max(hi - lo, 1e-9) > 0.55 : (v - lo) / Math.max(hi - lo, 1e-9) < 0.45;
  };
  if (!heat.rows.length) return <p className="text-[0.85rem] text-muted">Nothing to show for this selection.</p>;
  return (
    <div className="overflow-auto rounded-lg border border-line" style={{ maxHeight }}>
      <table className="tabular w-full border-collapse text-[0.8rem]">
        <thead className="sticky top-0 z-10 bg-panel-2">
          <tr>
            <th className="sticky left-0 z-20 bg-panel-2 px-2 py-1.5 text-left font-medium text-ink-2" />
            {heat.cols.map((c) => (
              <th key={c} className="px-1.5 py-1.5 text-center font-medium whitespace-nowrap text-ink-2">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {heat.rows.map((r, i) => (
            <tr key={r}>
              <th className="sticky left-0 z-10 bg-panel px-2 py-1 text-left font-medium whitespace-nowrap">{r}</th>
              {heat.values[i].map((v, j) => (
                <td key={j} className="border border-panel px-1.5 py-1 text-center" style={{ background: color(v), color: strong(v) ? "#ffffff" : undefined }}
                  title={`${r} · ${heat.cols[j]}: ${v === null ? "" : fmtInt(v)}`}>
                  {v === null ? "" : heat.format === "dec1" ? v.toFixed(1) : fmtInt(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function mix(a: string, b: string, t: number): string {
  const pa = hex(a), pb = hex(b);
  const c = pa.map((x, i) => Math.round(x + (pb[i] - x) * t));
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

function hex(h: string): number[] {
  const s = h.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16));
}
