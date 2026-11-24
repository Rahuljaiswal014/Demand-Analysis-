import { useMemo } from "react";
import { EChart } from "./EChart";
import { useTheme } from "../lib/theme";
import { fmtInt } from "../lib/format";

/** Ranked horizontal bars with the value written at the bar end (app.py `hbar`); largest at the top. */
export function HBar({ labels, values, colors, height, format = fmtInt }: {
  labels: string[]; values: number[]; colors?: string[]; height?: number; format?: (v: number) => string;
}) {
  const { palette } = useTheme();
  const h = height ?? Math.max(200, 28 * labels.length + 44);
  const option = useMemo(() => {
    // ECharts draws category axes bottom-up: reverse so the first (largest) item is on top
    const ys = [...labels].reverse();
    const data = [...values].reverse().map((v, i) => ({
      value: v,
      itemStyle: { color: colors ? [...colors].reverse()[i] : palette.series[0], borderRadius: [0, 3, 3, 0] },
    }));
    return {
      grid: { left: 8, right: 70, top: 6, bottom: 6, containLabel: true },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v: number) => format(v) },
      xAxis: { type: "value", show: false },
      yAxis: { type: "category", data: ys, axisTick: { show: false }, axisLine: { show: false } },
      series: [{ type: "bar", data, barMaxWidth: 22, label: { show: true, position: "right", color: palette.ink2, formatter: (p: { value: number }) => format(p.value) } }],
    };
  }, [labels, values, colors, palette, format]);
  return <EChart option={option} height={h} />;
}
