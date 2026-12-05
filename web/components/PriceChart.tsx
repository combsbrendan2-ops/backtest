"use client";
// Candlestick chart with volume, optional overlays (SMA, EMA, Bollinger) and
// optional lower panes (RSI, MACD). Indicators are computed from the full
// history, then the visible range is set, so a 1M view still has a valid 200-day SMA.
import { useEffect, useRef, useState } from "react";
import {
  CandlestickSeries, HistogramSeries, LineSeries, PriceScaleMode, createChart, type Time,
} from "lightweight-charts";
import { COLORS, baseOptions, toLineData } from "@/lib/chart";
import { bollinger, ema, macd, rsi, sma } from "@/lib/indicators";
import type { Bar } from "@/lib/api";
import { compact, num } from "@/lib/format";

export type Indicators = { sma50: boolean; sma200: boolean; ema20: boolean; bb: boolean; rsi: boolean; macd: boolean };
export const RANGES = { "1M": 21, "3M": 63, "6M": 126, "1Y": 252, "5Y": 1260, MAX: Infinity } as const;
export type Range = keyof typeof RANGES;

type Props = { bars: Bar[]; indicators: Indicators; log: boolean; range: Range };

export default function PriceChart({ bars, indicators, log, range }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<Bar | null>(null);

  useEffect(() => {
    if (!el.current || bars.length === 0) return;
    const chart = createChart(el.current, {
      ...baseOptions(),
      rightPriceScale: { borderColor: COLORS.border, mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
    });
    const times = bars.map((b) => b.time);
    const closes = bars.map((b) => b.close);

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: COLORS.up, downColor: COLORS.down, borderVisible: false,
      wickUpColor: COLORS.up, wickDownColor: COLORS.down, priceLineVisible: false,
    });
    candles.setData(bars.map((b) => ({ time: b.time as Time, open: b.open, high: b.high, low: b.low, close: b.close })));

    // Volume as a faint histogram in the bottom fifth of the price pane.
    const volume = chart.addSeries(HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    volume.setData(bars.map((b, i) => ({
      time: b.time as Time, value: b.volume,
      color: i > 0 && b.close < bars[i - 1].close ? "#eb626333" : "#0aac2333",
    })));

    const overlay = (values: (number | null)[], color: string, dashed = false) => {
      const s = chart.addSeries(LineSeries, { color, lineWidth: 1, lineStyle: dashed ? 2 : 0, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      s.setData(toLineData(times, values) as never);
    };
    if (indicators.sma50) overlay(sma(closes, 50), COLORS.s3);
    if (indicators.sma200) overlay(sma(closes, 200), COLORS.s4);
    if (indicators.ema20) overlay(ema(closes, 20), COLORS.s1);
    if (indicators.bb) {
      const b = bollinger(closes, 20, 2);
      overlay(b.upper, COLORS.s7, true); overlay(b.middle, COLORS.s7); overlay(b.lower, COLORS.s7, true);
    }

    // Lower panes.
    let pane = 1;
    if (indicators.rsi) {
      const s = chart.addSeries(LineSeries, { color: COLORS.s7, lineWidth: 1, priceLineVisible: false }, pane);
      s.setData(toLineData(times, rsi(closes, 14)) as never);
      s.createPriceLine({ price: 70, color: "#3d3d3d", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
      s.createPriceLine({ price: 30, color: "#3d3d3d", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
      pane++;
    }
    if (indicators.macd) {
      const m = macd(closes);
      const hist = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane);
      hist.setData(times.map((t, i) => (m.histogram[i] == null ? { time: t } : { time: t, value: m.histogram[i], color: m.histogram[i]! >= 0 ? "#0aac2366" : "#eb626366" })) as never);
      chart.addSeries(LineSeries, { color: COLORS.s1, lineWidth: 1, priceLineVisible: false }, pane).setData(toLineData(times, m.line) as never);
      chart.addSeries(LineSeries, { color: COLORS.s2, lineWidth: 1, priceLineVisible: false }, pane).setData(toLineData(times, m.signal) as never);
      pane++;
    }
    chart.panes().slice(1).forEach((p) => p.setHeight(110));

    // Visible range.
    const n = RANGES[range];
    if (Number.isFinite(n) && bars.length > n) {
      chart.timeScale().setVisibleRange({ from: times[bars.length - 1 - n] as Time, to: times[bars.length - 1] as Time });
    } else {
      chart.timeScale().fitContent();
    }

    chart.subscribeCrosshairMove((param) => {
      if (!param.time) return setHover(null);
      const i = times.indexOf(String(param.time));
      setHover(i >= 0 ? bars[i] : null);
    });
    return () => chart.remove();
  }, [bars, indicators, log, range]);

  const shown = hover ?? bars.at(-1);
  const height = 420 + (indicators.rsi ? 110 : 0) + (indicators.macd ? 110 : 0);
  return (
    <div>
      <div className="legend mono" style={{ minHeight: 22, marginBottom: 8 }}>
        {shown && (
          <>
            <span className="faint">{shown.time}</span>
            <span>O <span style={{ color: "var(--text)" }}>{num(shown.open)}</span></span>
            <span>H <span style={{ color: "var(--text)" }}>{num(shown.high)}</span></span>
            <span>L <span style={{ color: "var(--text)" }}>{num(shown.low)}</span></span>
            <span>C <span style={{ color: "var(--text)" }}>{num(shown.close)}</span></span>
            <span>Vol <span style={{ color: "var(--text)" }}>{compact(shown.volume)}</span></span>
          </>
        )}
      </div>
      <div ref={el} style={{ height }} />
    </div>
  );
}
