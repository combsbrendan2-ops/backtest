"use client";
// Security page: price chart with indicators, return/risk stats, fundamentals snapshot.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useApi, type Bar, type UniverseRow } from "@/lib/api";
import { compact, num, pct } from "@/lib/format";
import { useWatchlist } from "@/lib/watchlist";
import PriceChart, { RANGES, type Indicators, type Range } from "@/components/PriceChart";
import Pct from "@/components/Pct";
import { ErrorNotice, Skeleton } from "@/components/States";

type Stats = Record<string, number | string | null>;
type Fundamentals = Record<string, number | string | null>;

const INDICATORS: { key: keyof Indicators; label: string; color: string }[] = [
  { key: "ema20", label: "EMA 20", color: "var(--series-1)" },
  { key: "sma50", label: "SMA 50", color: "var(--series-3)" },
  { key: "sma200", label: "SMA 200", color: "var(--series-4)" },
  { key: "bb", label: "Bollinger", color: "var(--series-7)" },
  { key: "rsi", label: "RSI 14", color: "var(--series-7)" },
  { key: "macd", label: "MACD", color: "var(--series-1)" },
];

export default function SecurityPage() {
  const ticker = String(useParams().ticker).toUpperCase();
  const { data, error, loading } = useApi<{ bars: Bar[]; stats: Stats }>(`/api/prices/${ticker}`);
  const funda = useApi<Fundamentals>(`/api/fundamentals/${ticker}`);
  const universe = useApi<UniverseRow[]>("/api/universe");
  const watch = useWatchlist();
  const [range, setRange] = useState<Range>("1Y");
  const [log, setLog] = useState(false);
  const [ind, setInd] = useState<Indicators>({ ema20: false, sma50: true, sma200: true, bb: false, rsi: false, macd: false });

  const info = universe.data?.find((u) => u.ticker === ticker);
  const s = data?.stats;
  const last = data?.bars.at(-1);
  const prev = data?.bars.at(-2);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h1 className="page-title mono">{ticker}</h1>
            {info?.sector && <span className="badge">{info.sector}</span>}
            <button className="btn" onClick={() => watch.toggle(ticker)} style={{ height: 26 }}>
              {watch.has(ticker) ? "★ In watchlist" : "☆ Add to watchlist"}
            </button>
          </div>
          <p className="page-sub">{info?.name ?? " "}</p>
        </div>
        {last && (
          <div style={{ textAlign: "right" }}>
            <div className="mono" style={{ fontSize: 28, fontWeight: 500, letterSpacing: "-0.02em" }}>{num(last.close)}</div>
            <div className="mono" style={{ fontSize: 13 }}>
              <Pct v={prev ? last.close / prev.close - 1 : null} digits={2} /> <span className="faint">on {last.time}</span>
            </div>
          </div>
        )}
      </div>

      {error ? <ErrorNotice message={error} /> : (
        <>
          <div className="card card-pad" style={{ marginBottom: 16 }}>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center", marginBottom: 12 }}>
              <div className="seg" role="group" aria-label="Range">
                {(Object.keys(RANGES) as Range[]).map((r) => (
                  <button key={r} aria-pressed={range === r} onClick={() => setRange(r)}>{r}</button>
                ))}
              </div>
              <div className="seg" role="group" aria-label="Indicators">
                {INDICATORS.map((i) => (
                  <button key={i.key} aria-pressed={ind[i.key]} onClick={() => setInd((x) => ({ ...x, [i.key]: !x[i.key] }))}>
                    <span className="swatch" style={{ background: i.color, marginRight: 6, verticalAlign: "middle" }} />{i.label}
                  </button>
                ))}
              </div>
              <div className="seg" role="group" aria-label="Scale">
                <button aria-pressed={!log} onClick={() => setLog(false)}>Linear</button>
                <button aria-pressed={log} onClick={() => setLog(true)}>Log</button>
              </div>
              <Link href={`/compare?ticker=${ticker}`} className="btn" style={{ marginLeft: "auto" }}>Compare to SPY →</Link>
            </div>
            {loading || !data ? <Skeleton height={420} /> : <PriceChart bars={data.bars} indicators={ind} log={log} range={range} />}
            <p className="faint" style={{ fontSize: 12, margin: "8px 0 0" }}>
              Prices are adjusted for splits and dividends, so older prices are lower than the ones quoted at the time. The latest price is the real close.
            </p>
          </div>

          <h2 className="section-title">Returns and risk</h2>
          <div className="stats" style={{ marginBottom: 24 }}>
            {[
              ["1 month", s?.ret_1m], ["3 months", s?.ret_3m], ["YTD", s?.ret_ytd], ["1 year", s?.ret_1y],
              ["3 years", s?.ret_3y], ["5 years", s?.ret_5y],
            ].map(([label, v]) => (
              <div className="stat" key={label as string}>
                <div className="stat-label">{label}</div>
                <div className="stat-value"><Pct v={v as number | null} /></div>
              </div>
            ))}
            {[
              ["Volatility 1Y", pct(s?.vol_1y as number, 1, false)],
              ["Beta vs SPY 1Y", num(s?.beta_1y as number)],
              ["Max drawdown 1Y", pct(s?.max_drawdown_1y as number, 1, false)],
              ["Max drawdown (all)", pct(s?.max_drawdown as number, 1, false)],
              ["From 52W high", pct(s?.dist_from_high as number, 1, false)],
              ["History since", (s?.first_date as string) ?? "—"],
            ].map(([label, v]) => (
              <div className="stat" key={label}>
                <div className="stat-label">{label}</div>
                <div className="stat-value mono">{v}</div>
              </div>
            ))}
          </div>

          <h2 className="section-title">Fundamentals</h2>
          {funda.error ? <div className="notice">No fundamentals snapshot for {ticker}.</div> : (
            <div className="card">
              <div className="stats" style={{ border: 0, borderRadius: 0 }}>
                {[
                  ["Market cap", compact(funda.data?.market_cap as number)],
                  ["P/E (trailing)", num(funda.data?.trailing_pe as number, 1)],
                  ["P/E (forward)", num(funda.data?.forward_pe as number, 1)],
                  ["Dividend yield", funda.data?.dividend_yield == null ? "—" : `${num(funda.data.dividend_yield as number, 2)}%`],
                  ["Beta (Yahoo)", num(funda.data?.beta as number)],
                  ["52W low", num(funda.data?.low_52w as number)],
                  ["52W high", num(funda.data?.high_52w as number)],
                  ["Industry", (funda.data?.industry as string) ?? "—"],
                ].map(([label, v]) => (
                  <div className="stat" key={label}>
                    <div className="stat-label">{label}</div>
                    <div className="stat-value mono" style={{ fontSize: label === "Industry" ? 13 : 18 }}>{v}</div>
                  </div>
                ))}
              </div>
              <p className="faint" style={{ fontSize: 12, margin: 0, padding: "10px 14px", borderTop: "1px solid var(--border)" }}>
                Snapshot from Yahoo as of {String(funda.data?.asof ?? "—")}. Current values only, not history, so never used in backtests.
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
