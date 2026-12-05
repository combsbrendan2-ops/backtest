"use client";
// Data status: what was downloaded, what failed, and every quality issue found.
import Link from "next/link";
import { useMemo, useState } from "react";
import { useApi } from "@/lib/api";
import { ErrorNotice, Skeleton } from "@/components/States";

type PullRow = { ticker: string; status: string; rows: number; first_date: string; last_date: string; message: string };
type Issue = { ticker: string; level: "error" | "warn"; check: string; message: string };
type Status = { pull: PullRow[]; quality: Issue[]; excluded: Record<string, string> };

const CHECK_HELP: Record<string, string> = {
  split_jump: "Price jumped on a split day: the split was not adjusted. Ticker excluded from backtests.",
  unexplained_jump: "Moved more than 40% in a day with no split. Usually real (crashes, buyouts); worth a look.",
  dividend_sanity: "Dividend above 25% of the price: usually a special dividend or spin-off.",
  short_history: "Less than a year of data.",
  missing_days: "Some SPY trading days are missing for this ticker.",
  ohlc_inconsistent: "High/low don't contain open/close on some days.",
  missing_values: "Missing open, high, low or close values.",
  benchmark_dividends: "SPY's implied dividend yield is out of range.",
};

export default function DataPage() {
  const { data, error, loading } = useApi<Status>("/api/data-status");
  const [level, setLevel] = useState<"all" | "error" | "warn">("all");

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    (data?.pull ?? []).forEach((r) => (c[r.status] = (c[r.status] ?? 0) + 1));
    return c;
  }, [data]);
  const issues = (data?.quality ?? []).filter((i) => level === "all" || i.level === level);
  const failed = (data?.pull ?? []).filter((r) => r.status === "failed");

  return (
    <div className="page">
      <div className="page-header"><div>
        <h1 className="page-title">Data status</h1>
        <p className="page-sub">From the last <span className="mono">python scripts/pull_data.py</span> run. Nothing is filled in or patched by hand.</p>
      </div></div>
      {error ? <ErrorNotice message={error} /> : loading || !data ? <Skeleton /> : (
        <div className="grid">
          <div className="stats">
            {Object.entries(counts).map(([k, v]) => (
              <div className="stat" key={k}><div className="stat-label">{k}</div><div className="stat-value mono">{v}</div></div>
            ))}
            <div className="stat"><div className="stat-label">Quality errors</div><div className="stat-value mono">{data.quality.filter((i) => i.level === "error").length}</div></div>
            <div className="stat"><div className="stat-label">Quality warnings</div><div className="stat-value mono">{data.quality.filter((i) => i.level === "warn").length}</div></div>
          </div>

          {failed.length > 0 && (
            <div className="card">
              <h2 className="section-title" style={{ padding: "14px 14px 0" }}>Failed downloads</h2>
              <table className="table"><tbody>
                {failed.map((r) => <tr key={r.ticker}><td className="mono">{r.ticker}</td><td className="muted">{r.message}</td></tr>)}
              </tbody></table>
            </div>
          )}

          {Object.keys(data.excluded).length > 0 && (
            <div className="notice">
              <strong>Excluded from backtests:</strong>{" "}
              {Object.entries(data.excluded).map(([t, c]) => <span key={t}><Link className="mono" href={`/security/${t}`} style={{ textDecoration: "underline" }}>{t}</Link> ({c}) </span>)}
              because their data failed an error-level check.
            </div>
          )}

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 14 }}>
              <h2 className="section-title" style={{ margin: 0 }}>Quality issues</h2>
              <div className="seg" role="group" aria-label="Level">
                {(["all", "error", "warn"] as const).map((l) => <button key={l} aria-pressed={level === l} onClick={() => setLevel(l)}>{l}</button>)}
              </div>
            </div>
            <table className="table">
              <thead><tr><th style={{ position: "static" }}>Ticker</th><th style={{ position: "static" }}>Level</th><th style={{ position: "static" }}>Check</th><th style={{ position: "static" }}>Detail</th></tr></thead>
              <tbody>
                {issues.map((i, n) => (
                  <tr key={n}>
                    <td><Link href={`/security/${i.ticker}`} className="mono">{i.ticker}</Link></td>
                    <td><span className={`badge ${i.level === "error" ? "down" : ""}`}>{i.level === "error" ? "✕ error" : "! warn"}</span></td>
                    <td className="mono" title={CHECK_HELP[i.check]}>{i.check}</td>
                    <td className="muted">{i.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
