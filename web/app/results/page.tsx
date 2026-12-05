"use client";
// Out-of-sample results of the FROZEN strategy (written by research/test_oos.py).
// Until that script has run, this page explains the protocol instead.
import { useApi, type Metrics, type Point } from "@/lib/api";
import { COLORS } from "@/lib/chart";
import { num, pct } from "@/lib/format";
import LineChart from "@/components/LineChart";
import MetricsTable from "@/components/MetricsTable";
import { ErrorNotice, Skeleton } from "@/components/States";

type Results = {
  strategy: string; description: string; params: Record<string, number>;
  frozen_at: string; freeze_commit: string; code_sha256: string; run_at: string;
  test_start: string; test_end: string; costs: Record<string, number>;
  metrics: { strategy: Metrics; benchmark: Metrics };
  train_metrics: { strategy: Metrics; benchmark: Metrics };
  equity: Point[]; benchmark_equity: Point[]; drawdown: Point[]; benchmark_drawdown: Point[];
  robustness: {
    sensitivity: { param: string; value: number; cagr: number | null; sharpe: number | null; max_drawdown: number | null }[];
    costs: { label: string; total_bps: number; cagr: number | null; sharpe: number | null }[];
  };
  verdict: string; limitations: string[];
  reruns: number;
};

const STEPS = [
  ["Train", "Design and tune on 2010–2024 only, in the Backtest Lab or research/train.py."],
  ["Check robustness", "research/robustness.py: parameter sensitivity and 2× / 5× costs, train window only."],
  ["Freeze", "research/freeze.py saves the code hash and parameters; commit that file before testing."],
  ["Test once", "research/test_oos.py runs the frozen strategy on 2025-01-01 to today, and refuses if anything changed."],
];

export default function ResultsPage() {
  const { data, error, loading } = useApi<Results>("/api/results");

  if (loading) return <div className="page"><Skeleton height={500} /></div>;
  // A 404 means "not run yet"; anything else is a real error and is shown as one.
  if (error && !error.startsWith("No out-of-sample results")) return <div className="page"><ErrorNotice message={error} /></div>;
  if (error || !data) {
    return (
      <div className="page">
        <div className="page-header"><div>
          <h1 className="page-title">Out-of-sample results</h1>
          <p className="page-sub">Nothing here yet: no strategy has been frozen and tested.</p>
        </div></div>
        <div className="card" style={{ maxWidth: 720 }}>
          {STEPS.map(([title, text], i) => (
            <div key={title} style={{ display: "flex", gap: 14, padding: 16, borderBottom: i < STEPS.length - 1 ? "1px solid var(--border)" : 0 }}>
              <span className="mono faint" style={{ width: 20 }}>{i + 1}</span>
              <div><div style={{ fontWeight: 500 }}>{title}</div><div className="muted" style={{ fontSize: 13 }}>{text}</div></div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  const s = data.metrics.strategy, b = data.metrics.benchmark;
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Out-of-sample results</h1>
          <p className="page-sub">
            <span className="mono">{data.strategy}</span> · frozen {data.frozen_at.slice(0, 10)} (commit <span className="mono">{data.freeze_commit.slice(0, 7)}</span>) ·
            tested <span className="mono">{data.test_start}</span> to <span className="mono">{data.test_end}</span>, costs included
          </p>
        </div>
        <span className="badge">Run once · not re-tuned</span>
      </div>

      {data.reruns > 0 && (
        <div className="notice" style={{ marginBottom: 16 }}>
          The test was re-run {data.reruns} more time(s) after this. Shown here is the <strong>first</strong> run, which is
          the one that counts; re-runs are saved separately in <span className="mono">research/results/</span>.
        </div>
      )}
      <div className="notice" style={{ marginBottom: 16, fontSize: 14 }}><strong>Verdict.</strong> {data.verdict}</div>

      <div className="grid">
        <div className="card card-pad">
          <h2 className="section-title">Growth of $1, out of sample</h2>
          <LineChart height={340} baseline={1} format={(v) => `$${v.toFixed(3)}`} series={[
            { id: "s", label: data.strategy, color: COLORS.s1, data: data.equity },
            { id: "b", label: "SPY buy & hold", color: COLORS.s2, data: data.benchmark_equity },
          ]} />
        </div>
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
          <div className="card"><MetricsTable strategy={s} benchmark={b} name={`${data.strategy} (test)`} /></div>
          <div className="card card-pad">
            <h2 className="section-title">Drawdown from peak</h2>
            <LineChart height={260} baseline={0} format={(v) => pct(v, 0, false)} series={[
              { id: "s", label: data.strategy, color: COLORS.s1, data: data.drawdown },
              { id: "b", label: "SPY", color: COLORS.s2, data: data.benchmark_drawdown },
            ]} />
          </div>
        </div>

        <h2 className="section-title" style={{ marginTop: 16 }}>Train window, for context (2010–2024)</h2>
        <div className="card"><MetricsTable strategy={data.train_metrics.strategy} benchmark={data.train_metrics.benchmark} name={`${data.strategy} (train)`} /></div>

        <h2 className="section-title" style={{ marginTop: 16 }}>Robustness (train window only)</h2>
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
          <div className="card">
            <table className="table">
              <thead><tr><th style={{ position: "static" }}>Parameter</th><th className="num" style={{ position: "static" }}>Value</th><th className="num" style={{ position: "static" }}>CAGR</th><th className="num" style={{ position: "static" }}>Sharpe</th><th className="num" style={{ position: "static" }}>Max DD</th></tr></thead>
              <tbody>
                {data.robustness.sensitivity.map((r) => (
                  <tr key={`${r.param}-${r.value}`} style={data.params[r.param] === r.value ? { background: "var(--bg-2)" } : undefined}>
                    <td className="mono">{r.param}{data.params[r.param] === r.value ? " (chosen)" : ""}</td>
                    <td className="num">{r.value}</td><td className="num">{pct(r.cagr, 1, false)}</td>
                    <td className="num">{num(r.sharpe)}</td><td className="num">{pct(r.max_drawdown, 1, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card">
            <table className="table">
              <thead><tr><th style={{ position: "static" }}>Cost scenario</th><th className="num" style={{ position: "static" }}>Per trade</th><th className="num" style={{ position: "static" }}>CAGR</th><th className="num" style={{ position: "static" }}>Sharpe</th></tr></thead>
              <tbody>
                {data.robustness.costs.map((r) => (
                  <tr key={r.label}><td>{r.label}</td><td className="num">{r.total_bps} bps</td><td className="num">{pct(r.cagr, 1, false)}</td><td className="num">{num(r.sharpe)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <h2 className="section-title" style={{ marginTop: 16 }}>Limitations</h2>
        <div className="card card-pad">
          <ul style={{ margin: 0, paddingLeft: 18, color: "var(--text-2)", display: "grid", gap: 6 }}>
            {data.limitations.map((l) => <li key={l}>{l}</li>)}
          </ul>
        </div>
        <p className="faint mono" style={{ fontSize: 11 }}>code sha256 {data.code_sha256} · run {data.run_at}</p>
      </div>
    </div>
  );
}
