import { memo, useMemo } from "react";
import ReactECharts from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { BarChart, HeatmapChart, LineChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, VisualMapComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsCoreOption } from "echarts/core";
import { useTheme } from "../lib/theme";

// Only the chart types the dashboard uses are bundled: line, bar, heatmap.
echarts.use([LineChart, BarChart, HeatmapChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, VisualMapComponent,
  DataZoomComponent, CanvasRenderer]);

/** One themed chart. `option` is a plain ECharts option; text, grid and axis colours come from the active theme. */
export const EChart = memo(function EChart({ option, height = 320 }: { option: EChartsCoreOption; height?: number }) {
  const { palette } = useTheme();
  const themed = useMemo(() => {
    const axis = { axisLine: { lineStyle: { color: palette.axis } }, axisLabel: { color: palette.ink2 }, splitLine: { lineStyle: { color: palette.grid } } };
    const o = option as Record<string, unknown>;
    // the page's settings are merged over the theme's, so a page can set a legend or grid without losing the theme
    return {
      color: palette.series,
      textStyle: { color: palette.ink2, fontFamily: "Segoe UI, system-ui, sans-serif" },
      ...option,
      grid: { left: 8, right: 16, top: 28, bottom: 8, containLabel: true, ...(o.grid as object) },
      tooltip: { trigger: "axis", backgroundColor: palette.mid, borderColor: palette.axis, textStyle: { color: palette.ink }, ...(o.tooltip as object) },
      legend: o.legend === undefined ? undefined : { textStyle: { color: palette.ink2 }, top: 0, type: "scroll", ...(o.legend as object) },
      xAxis: merge(option.xAxis, axis),
      yAxis: merge(option.yAxis, axis),
    } as EChartsCoreOption;
  }, [option, palette]);
  return <ReactECharts echarts={echarts} option={themed} notMerge lazyUpdate style={{ height, width: "100%" }} />;
});

function merge(axes: unknown, base: object) {
  if (!axes) return undefined;
  return Array.isArray(axes) ? axes.map((a) => ({ ...base, ...a })) : { ...base, ...(axes as object) };
}
