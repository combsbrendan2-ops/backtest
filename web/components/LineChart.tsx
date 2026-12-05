"use client";
// Line (or area) chart for one or more series on ONE y-axis, with a legend
// that shows each series' value under the crosshair.
import { useEffect, useRef, useState } from "react";
import { AreaSeries, LineSeries, PriceScaleMode, createChart, type IChartApi, type ISeriesApi, type Time } from "lightweight-charts";
import { baseOptions } from "@/lib/chart";
import type { Point } from "@/lib/api";

export type SeriesSpec = { id: string; label: string; color: string; data: Point[]; area?: boolean; dashed?: boolean };

type Props = {
  series: SeriesSpec[];
  height?: number;
  format?: (v: number) => string;
  log?: boolean;
  baseline?: number; // draw a reference line, e.g. 100 for rebased series or 0
};

const defaultFormat = (v: number) => v.toFixed(2);

export default function LineChart({ series, height = 320, format = defaultFormat, log = false, baseline }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [hover, setHover] = useState<{ time: string; values: Record<string, number> } | null>(null);

  useEffect(() => {
    if (!el.current) return;
    const chart = createChart(el.current, {
      ...baseOptions(),
      localization: { priceFormatter: format },
      rightPriceScale: { borderColor: "#1f1f1f", mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
    });
    chartRef.current = chart;
    const handles: [SeriesSpec, ISeriesApi<"Line" | "Area">][] = [];

    for (const s of series) {
      const handle = s.area
        ? chart.addSeries(AreaSeries, { lineColor: s.color, topColor: `${s.color}00`, bottomColor: `${s.color}40`, lineWidth: 2, invertFilledArea: true, priceLineVisible: false, lastValueVisible: false })
        : chart.addSeries(LineSeries, { color: s.color, lineWidth: 2, lineStyle: s.dashed ? 2 : 0, priceLineVisible: false });
      handle.setData(s.data.map((p) => ({ time: p.time as Time, value: p.value })));
      handles.push([s, handle]);
    }
    if (baseline !== undefined && handles.length) {
      handles[0][1].createPriceLine({ price: baseline, color: "#3d3d3d", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
    }
    chart.timeScale().fitContent();

    chart.subscribeCrosshairMove((param) => {
      if (!param.time) return setHover(null);
      const values: Record<string, number> = {};
      for (const [spec, h] of handles) {
        const d = param.seriesData.get(h) as { value?: number } | undefined;
        if (d?.value !== undefined) values[spec.id] = d.value;
      }
      setHover({ time: String(param.time), values });
    });
    return () => { chart.remove(); chartRef.current = null; };
  }, [series, log, baseline, format]);

  return (
    <div>
      <div className="legend" style={{ minHeight: 22, marginBottom: 8 }}>
        {series.map((s) => {
          const last = s.data.at(-1)?.value;
          const v = hover ? hover.values[s.id] : last;
          return (
            <span key={s.id} className="legend-item">
              <span className="swatch" style={{ background: s.color }} />
              {s.label}
              <span className="mono" style={{ color: "var(--text)" }}>{v === undefined ? "—" : format(v)}</span>
            </span>
          );
        })}
        <span className="faint mono" style={{ marginLeft: "auto" }}>{hover?.time ?? ""}</span>
      </div>
      <div ref={el} style={{ height }} />
    </div>
  );
}
