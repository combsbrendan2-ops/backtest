"use client";
// Watchlist: your tickers (or the whole universe) with returns and a sparkline.
import Link from "next/link";
import { useMemo, useState } from "react";
import { useApi, type SummaryRow, type UniverseRow } from "@/lib/api";
import { useWatchlist } from "@/lib/watchlist";
import { num, pct } from "@/lib/format";
import Pct from "@/components/Pct";
import Sparkline from "@/components/Sparkline";
import { ErrorNotice, Skeleton } from "@/components/States";

const SECTORS: Record<string, string> = {
  XLK: "Technology", XLF: "Financials", XLV: "Health Care", XLY: "Cons. Discretionary", XLP: "Cons. Staples",
  XLE: "Energy", XLI: "Industrials", XLB: "Materials", XLU: "Utilities", XLRE: "Real Estate", XLC: "Communication",
};

type SortKey = "ticker" | "last" | "chg_1d" | "ret_1m" | "ret_3m" | "ret_ytd" | "ret_1y" | "vol_1y" | "dist_from_high";
const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "last", label: "Last" }, { key: "chg_1d", label: "1D" }, { key: "ret_1m", label: "1M" }, { key: "ret_3m", label: "3M" },
  { key: "ret_ytd", label: "YTD" }, { key: "ret_1y", label: "1Y" }, { key: "vol_1y", label: "Vol 1Y" }, { key: "dist_from_high", label: "From 52W high" },
];

export default function WatchlistPage() {
  const summary = useApi<SummaryRow[]>("/api/summary");
  const universe = useApi<UniverseRow[]>("/api/universe");
  const watch = useWatchlist();
  const [view, setView] = useState<"watchlist" | "all">("watchlist");
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "ticker", desc: false });

  const names = useMemo(() => Object.fromEntries((universe.data ?? []).map((u) => [u.ticker, u])), [universe.data]);
  const byTicker = useMemo(() => Object.fromEntries((summary.data ?? []).map((r) => [r.ticker, r])), [summary.data]);

  const rows = useMemo(() => {
    let list = summary.data ?? [];
    if (view === "watchlist") list = list.filter((r) => watch.has(r.ticker));
    const q = filter.trim().toUpperCase();
    if (q) list = list.filter((r) => r.ticker.includes(q) || (names[r.ticker]?.name ?? "").toUpperCase().includes(q));
    const dir = sort.desc ? -1 : 1;
    return [...list].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key];
      if (x == null) return 1;
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * dir;
    });
  }, [summary.data, view, filter, sort, watch, names]);

  const clickSort = (key: SortKey) =>
    setSort((s) => (s.key === key ? { key, desc: !s.desc } : { key, desc: key !== "ticker" }));
  const lastDate = summary.data?.find((r) => r.ticker === "SPY")?.last_date;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Watchlist</h1>
          <p className="page-sub">
            {lastDate ? <>Data through <span className="mono">{lastDate}</span> · </> : null}
            Returns include dividends
          </p>
        </div>
      </div>

      <h2 className="section-title">Sectors</h2>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", marginBottom: 32 }}>
        {Object.entries(SECTORS).map(([t, label]) => {
          const r = byTicker[t];
          return (
            <Link key={t} href={`/security/${t}`} className="card card-pad" style={{ padding: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span className="mono" style={{ fontWeight: 500 }}>{t}</span>
                <Pct v={r?.chg_1d} />
              </div>
              <div className="faint" style={{ fontSize: 12, margin: "2px 0 6px" }}>{label}</div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                <span className="muted">1M</span><Pct v={r?.ret_1m} />
              </div>
            </Link>
          );
        })}
      </div>

      <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 12, flexWrap: "wrap" }}>
        <div className="seg" role="group" aria-label="Which tickers">
          <button aria-pressed={view === "watchlist"} onClick={() => setView("watchlist")}>Watchlist · {watch.list.length}</button>
          <button aria-pressed={view === "all"} onClick={() => setView("all")}>All tickers · {summary.data?.length ?? "…"}</button>
        </div>
        <div style={{ width: 240 }}>
          <label htmlFor="filter" className="label" style={{ position: "absolute", left: -9999 }}>Filter</label>
          <input id="filter" className="input" placeholder="Filter by ticker or name" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
      </div>

      {summary.error ? <ErrorNotice message={summary.error} /> : summary.loading ? <Skeleton height={480} /> : (
        <div className="card" style={{ overflow: "visible" }}>
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 36 }} aria-label="In watchlist" />
                <th className="sortable" onClick={() => clickSort("ticker")}>Ticker {sort.key === "ticker" ? (sort.desc ? "↓" : "↑") : ""}</th>
                <th>Name</th>
                {COLUMNS.map((c) => (
                  <th key={c.key} className="sortable num" onClick={() => clickSort(c.key)} aria-sort={sort.key === c.key ? (sort.desc ? "descending" : "ascending") : "none"}>
                    {c.label} {sort.key === c.key ? (sort.desc ? "↓" : "↑") : ""}
                  </th>
                ))}
                <th className="num">3M</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.ticker}>
                  <td>
                    <button onClick={() => watch.toggle(r.ticker)} aria-label={watch.has(r.ticker) ? `Remove ${r.ticker} from watchlist` : `Add ${r.ticker} to watchlist`}
                      style={{ background: "none", border: 0, cursor: "pointer", color: watch.has(r.ticker) ? "var(--series-4)" : "var(--text-3)", fontSize: 14, padding: 0 }}>
                      {watch.has(r.ticker) ? "★" : "☆"}
                    </button>
                  </td>
                  <td><Link href={`/security/${r.ticker}`} className="mono" style={{ fontWeight: 500 }}>{r.ticker}</Link></td>
                  <td className="muted" style={{ maxWidth: 240, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{names[r.ticker]?.name ?? "—"}</td>
                  <td className="num">{num(r.last)}</td>
                  <td><Pct v={r.chg_1d} digits={2} /></td>
                  <td><Pct v={r.ret_1m} /></td>
                  <td><Pct v={r.ret_3m} /></td>
                  <td><Pct v={r.ret_ytd} /></td>
                  <td><Pct v={r.ret_1y} /></td>
                  <td className="num muted">{pct(r.vol_1y, 1, false)}</td>
                  <td className="num muted">{pct(r.dist_from_high, 1, false)}</td>
                  <td className="num"><Sparkline values={r.spark} /></td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr><td colSpan={12} className="muted" style={{ padding: 24, textAlign: "center" }}>
                  {view === "watchlist" && !filter ? "Your watchlist is empty. Switch to All tickers and press ☆ to add some." : `No tickers match “${filter}”.`}
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
