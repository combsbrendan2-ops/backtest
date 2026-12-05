"use client";
// Types for API responses and a tiny data-fetching hook.
import { useEffect, useState } from "react";

export type Point = { time: string; value: number };
export type Bar = { time: string; open: number; high: number; low: number; close: number; volume: number };
export type SummaryRow = {
  ticker: string; last: number | null; last_date: string; chg_1d: number | null; ret_1m: number | null;
  ret_3m: number | null; ret_ytd: number | null; ret_1y: number | null; vol_1y: number | null;
  dist_from_high: number | null; spark: number[];
};
export type UniverseRow = { ticker: string; name: string | null; sector: string | null };
export type Metrics = Record<
  "total_return" | "cagr" | "volatility" | "sharpe" | "max_drawdown" | "win_rate_days" | "win_rate_months" | "annual_turnover" | "total_costs",
  number | null
>;
export type StrategyInfo = { name: string; description: string; params: Record<string, number> };
export type BacktestResponse = {
  strategy: string; params: Record<string, number>;
  metrics: { strategy: Metrics; benchmark: Metrics };
  equity: Point[]; benchmark_equity: Point[]; drawdown: Point[]; benchmark_drawdown: Point[];
  monthly_turnover: Point[]; blocked_trades: number; excluded: Record<string, string>;
  latest_weights: Record<string, number>;
};

export async function getJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new Error(detail);
  }
  return res.json();
}

/** Fetch JSON when `url` changes. Returns { data, error, loading }. */
export function useApi<T>(url: string | null) {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({
    data: null, error: null, loading: !!url,
  });
  useEffect(() => {
    if (!url) return;
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, error: null }));
    getJSON<T>(url)
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((e: Error) => !cancelled && setState({ data: null, error: e.message, loading: false }));
    return () => { cancelled = true; };
  }, [url]);
  return state;
}
