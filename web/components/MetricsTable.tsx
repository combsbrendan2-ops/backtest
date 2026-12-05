// Strategy vs SPY metrics, side by side, with the difference.
import type { Metrics } from "@/lib/api";
import { num, pct, signClass } from "@/lib/format";

const ROWS: { key: keyof Metrics; label: string; kind: "pct" | "num"; higherIsBetter?: boolean }[] = [
  { key: "total_return", label: "Total return", kind: "pct", higherIsBetter: true },
  { key: "cagr", label: "Annualized return (CAGR)", kind: "pct", higherIsBetter: true },
  { key: "volatility", label: "Volatility (annualized)", kind: "pct" },
  { key: "sharpe", label: "Sharpe ratio (vs T-bills)", kind: "num", higherIsBetter: true },
  { key: "max_drawdown", label: "Max drawdown", kind: "pct", higherIsBetter: true },
  { key: "win_rate_days", label: "Win rate (days)", kind: "pct" },
  { key: "win_rate_months", label: "Win rate (months)", kind: "pct" },
  { key: "annual_turnover", label: "Turnover (× per year)", kind: "num" },
  { key: "total_costs", label: "Trading costs paid", kind: "pct" },
];

export default function MetricsTable({ strategy, benchmark, name = "Strategy" }: { strategy: Metrics; benchmark: Metrics; name?: string }) {
  const fmt = (v: number | null, kind: "pct" | "num") => (kind === "pct" ? pct(v, 1, false) : num(v, 2));
  return (
    <table className="table">
      <thead>
        <tr>
          <th style={{ position: "static" }}>Metric</th>
          <th className="num" style={{ position: "static" }}><span className="legend-item"><span className="swatch" style={{ background: "var(--series-1)" }} />{name}</span></th>
          <th className="num" style={{ position: "static" }}><span className="legend-item"><span className="swatch" style={{ background: "var(--series-2)" }} />SPY</span></th>
          <th className="num" style={{ position: "static" }}>Difference</th>
        </tr>
      </thead>
      <tbody>
        {ROWS.map((r) => {
          const s = strategy[r.key], b = benchmark[r.key];
          const diff = s != null && b != null && r.higherIsBetter !== undefined ? s - b : null;
          return (
            <tr key={r.key}>
              <td className="muted">{r.label}</td>
              <td className="num">{fmt(s, r.kind)}</td>
              <td className="num">{fmt(b, r.kind)}</td>
              <td className={`num ${r.higherIsBetter ? signClass(diff) : ""}`}>
                {diff == null ? "—" : r.kind === "pct" ? pct(diff, 1) : `${diff > 0 ? "+" : ""}${num(diff, 2)}`}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
