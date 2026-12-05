// Shared look for every chart: dark surface, recessive grid, Geist type.
import { ColorType, CrosshairMode, type DeepPartial, type ChartOptions } from "lightweight-charts";

export const COLORS = {
  surface: "#0a0a0a",
  grid: "#161616",
  border: "#1f1f1f",
  text: "#a1a1a1",
  crosshair: "#4d4d4d",
  s1: "#338ced", // ticker / strategy
  s2: "#e76624", // SPY benchmark
  s3: "#00a888",
  s4: "#d28e05",
  s7: "#9887ef",
  up: "#0aac23",
  down: "#eb6263",
};

export function baseOptions(): DeepPartial<ChartOptions> {
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: COLORS.surface },
      textColor: COLORS.text,
      fontFamily: "var(--font-mono), ui-monospace, monospace",
      fontSize: 11,
      attributionLogo: false,
      panes: { separatorColor: COLORS.border, separatorHoverColor: "#2e2e2e" },
    },
    grid: { vertLines: { color: COLORS.grid }, horzLines: { color: COLORS.grid } },
    rightPriceScale: { borderColor: COLORS.border },
    // Low minimum spacing so 15 years of daily data fit on screen when zoomed out.
    timeScale: { borderColor: COLORS.border, minBarSpacing: 0.05 },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: COLORS.crosshair, labelBackgroundColor: "#1f1f1f" },
      horzLine: { color: COLORS.crosshair, labelBackgroundColor: "#1f1f1f" },
    },
  };
}

/** Convert an array with nulls into chart data; nulls become gaps ("whitespace"). */
export function toLineData(times: string[], values: (number | null)[]) {
  return times.map((time, i) => (values[i] == null ? { time } : { time, value: values[i] as number }));
}
