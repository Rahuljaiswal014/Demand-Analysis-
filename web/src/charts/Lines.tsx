import { useMemo } from "react";
import { EChart } from "./EChart";
import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";

export interface LinesData {
  x: string[];
  series: { name: string; values: (number | null)[]; color?: string | null }[];
}

/** Line chart from a server "lines" payload (app.py `lines`). Colours: "seriesN", "muted", a hex value, or the palette by position. */
export function Lines({ data, height = 320, yName, markX, markLabel, format = fmtInt, points = false }: {
  data: LinesData; height?: number; yName?: string; markX?: string | null; markLabel?: string; format?: (v: number) => string; points?: boolean;
}) {
  const { palette } = useTheme();
  const option = useMemo(() => {
    const resolve = (c: string | null | undefined, i: number) => {
      if (!c) return palette.series[i % 8];
      if (c === "muted") return palette.muted;
      if (c === "ink2") return palette.ink2;
      const m = /^series(\d)$/.exec(c);
      return m ? palette.series[Number(m[1])] : c;
    };
    const many = data.series.length > 1;
    return {
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "" : format(v)) },
      legend: many ? { data: data.series.map((s) => s.name) } : undefined,
      grid: { left: 8, right: 16, top: many ? 34 : 24, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: data.x, boundaryGap: false },
      yAxis: { type: "value", name: yName, nameTextStyle: { color: palette.muted, align: "left" } },
      series: data.series.map((s, i) => ({
        name: s.name, type: "line", data: s.values, showSymbol: points, symbolSize: 6, connectNulls: false,
        lineStyle: { width: 2, color: resolve(s.color, i) }, itemStyle: { color: resolve(s.color, i) },
        ...(i === 0 && markX ? { markLine: { silent: true, symbol: "none", lineStyle: { color: palette.axis, type: "dashed" },
          label: { formatter: markLabel ?? "", color: palette.muted }, data: [{ xAxis: markX }] } } : {}),
      })),
    };
  }, [data, palette, yName, markX, markLabel, format, points]);
  return <EChart option={option} height={height} />;
}
