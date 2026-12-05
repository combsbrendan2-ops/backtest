"use client";
// Backtest Lab: pick a strategy, tune it, set costs, run it on the TRAIN window.
// The out-of-sample period (2025+) is locked here; the API refuses it.
import { useEffect, useState } from "react";
import { getJSON, useApi, type BacktestResponse, type StrategyInfo } from "@/lib/api";
import { COLORS } from "@/lib/chart";
import { pct } from "@/lib/format";
import LineChart from "@/components/LineChart";
import MetricsTable from "@/components/MetricsTable";
import { ErrorNotice, Skeleton } from "@/components/States";

const TRAIN_START = "2010-01-01";
const TRAIN_END = "2024-12-31";

type Form = {
  strategy: string; params: Record<string, number>; start: string; end: string; freq: "D" | "W" | "M";
  commission_bps: number; slippage_bps: number; borrow_annual: number; max_gross: number;
};

export default function LabPage() {
  const list = useApi<StrategyInfo[]>("/api/strategies");
  const [form, setForm] = useState<Form | null>(null);
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [log, setLog] = useState(true);

  // Default to the first strategy once the list arrives.
  useEffect(() => {
    if (list.data && !form) {
      const s = list.data.find((x) => x.name === "momentum") ?? list.data[0];
      setForm({ strategy: s.name, params: { ...s.params }, start: TRAIN_START, end: TRAIN_END, freq: "M",
        commission_bps: 5, slippage_bps: 5, borrow_annual: 0.005, max_gross: 2 });
    }
  }, [list.data, form]);

  const info = list.data?.find((s) => s.name === form?.strategy);
  const set = (patch: Partial<Form>) => setForm((f) => (f ? { ...f, ...patch } : f));

  const run = async () => {
    if (!form) return;
    setRunning(true); setError(null);
    try {
      setResult(await getJSON<BacktestResponse>("/api/backtest", {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(form),
      }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Backtest Lab</h1>
          <p className="page-sub">Design and tune on the train window ({TRAIN_START} to {TRAIN_END}). Signals at the close trade at the next open, after costs.</p>
        </div>
        <span className="badge">Test period 2025+ locked</span>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "300px 1fr", alignItems: "start" }}>
        <aside className="card card-pad" style={{ position: "sticky", top: 72 }}>
          {!form ? <Skeleton height={400} /> : (
            <form onSubmit={(e) => { e.preventDefault(); run(); }} style={{ display: "grid", gap: 14 }}>
              <div>
                <label className="label" htmlFor="strategy">Strategy</label>
                <select id="strategy" className="input" value={form.strategy}
                  onChange={(e) => { const s = list.data!.find((x) => x.name === e.target.value)!; set({ strategy: s.name, params: { ...s.params } }); }}>
                  {list.data!.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
                </select>
                <p className="faint" style={{ fontSize: 12, margin: "6px 0 0" }}>{info?.description}</p>
              </div>

              {Object.keys(form.params).length > 0 && (
                <fieldset style={{ border: 0, padding: 0, margin: 0, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <legend className="label">Parameters</legend>
                  {Object.entries(form.params).map(([k, v]) => (
                    <div key={k}>
                      <label className="label" htmlFor={`p-${k}`}>{k}</label>
                      <input id={`p-${k}`} className="input mono" type="number" value={v}
                        onChange={(e) => set({ params: { ...form.params, [k]: Number(e.target.value) } })} />
                    </div>
                  ))}
                </fieldset>
              )}

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div><label className="label" htmlFor="start">Start</label>
                  <input id="start" className="input mono" type="date" min="2008-01-01" max={TRAIN_END} value={form.start} onChange={(e) => set({ start: e.target.value })} /></div>
                <div><label className="label" htmlFor="end">End</label>
                  <input id="end" className="input mono" type="date" min="2008-01-01" max={TRAIN_END} value={form.end} onChange={(e) => set({ end: e.target.value })} /></div>
              </div>

              <div>
                <span className="label">Rebalance</span>
                <div className="seg" role="group" aria-label="Rebalance frequency">
                  {(["D", "W", "M"] as const).map((f) => (
                    <button type="button" key={f} aria-pressed={form.freq === f} onClick={() => set({ freq: f })}>{{ D: "Daily", W: "Weekly", M: "Monthly" }[f]}</button>
                  ))}
                </div>
              </div>

              <fieldset style={{ border: 0, padding: 0, margin: 0, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <legend className="label">Costs and limits</legend>
                <div><label className="label" htmlFor="comm">Commission (bps)</label><input id="comm" className="input mono" type="number" step="0.5" min="0" value={form.commission_bps} onChange={(e) => set({ commission_bps: Number(e.target.value) })} /></div>
                <div><label className="label" htmlFor="slip">Slippage (bps)</label><input id="slip" className="input mono" type="number" step="0.5" min="0" value={form.slippage_bps} onChange={(e) => set({ slippage_bps: Number(e.target.value) })} /></div>
                <div><label className="label" htmlFor="borrow">Borrow fee (%/yr)</label><input id="borrow" className="input mono" type="number" step="0.1" min="0" value={+(form.borrow_annual * 100).toFixed(4)} onChange={(e) => set({ borrow_annual: Number(e.target.value) / 100 })} /></div>
                <div><label className="label" htmlFor="gross">Max gross (×)</label><input id="gross" className="input mono" type="number" step="0.1" min="0" value={form.max_gross} onChange={(e) => set({ max_gross: Number(e.target.value) })} /></div>
              </fieldset>

              <button className="btn btn-primary" type="submit" disabled={running} style={{ justifyContent: "center", height: 36 }}>
                {running ? "Running…" : "Run backtest"}
              </button>
            </form>
          )}
        </aside>

        <section className="grid">
          {error && <ErrorNotice message={error} />}
          {running && !result && <Skeleton height={560} />}
          {!result && !running && !error && (
            <div className="card card-pad" style={{ display: "grid", placeItems: "center", minHeight: 360, textAlign: "center" }}>
              <div>
                <p style={{ margin: 0, fontWeight: 500 }}>No backtest yet</p>
                <p className="muted" style={{ margin: "4px 0 16px" }}>Pick a strategy and press Run. Results are always shown next to SPY buy-and-hold.</p>
                <button className="btn btn-primary" onClick={run} disabled={!form}>Run backtest</button>
              </div>
            </div>
          )}
          {result && (
            <div className="grid" style={{ opacity: running ? 0.5 : 1, transition: "opacity .15s" }}>
              <div className="card card-pad">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <h2 className="section-title" style={{ margin: 0 }}>Growth of $1</h2>
                  <div className="seg" role="group" aria-label="Scale">
                    <button aria-pressed={!log} onClick={() => setLog(false)}>Linear</button>
                    <button aria-pressed={log} onClick={() => setLog(true)}>Log</button>
                  </div>
                </div>
                <LineChart height={340} log={log} baseline={1} format={(v) => `$${v.toFixed(2)}`} series={[
                  { id: "s", label: result.strategy, color: COLORS.s1, data: result.equity },
                  { id: "b", label: "SPY buy & hold", color: COLORS.s2, data: result.benchmark_equity },
                ]} />
              </div>
              <div className="card">
                <MetricsTable strategy={result.metrics.strategy} benchmark={result.metrics.benchmark} name={result.strategy} />
              </div>
              <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))" }}>
                <div className="card card-pad">
                  <h2 className="section-title">Drawdown from peak</h2>
                  <LineChart height={220} baseline={0} format={(v) => pct(v, 0, false)} series={[
                    { id: "s", label: result.strategy, color: COLORS.s1, data: result.drawdown },
                    { id: "b", label: "SPY", color: COLORS.s2, data: result.benchmark_drawdown },
                  ]} />
                </div>
                <div className="card card-pad">
                  <h2 className="section-title">Monthly turnover (share of portfolio traded)</h2>
                  <LineChart height={220} format={(v) => pct(v, 0, false)} series={[
                    { id: "t", label: "Turnover", color: COLORS.s1, data: result.monthly_turnover },
                  ]} />
                </div>
              </div>
              <div className="card card-pad">
                <h2 className="section-title">Holdings at the end of the window</h2>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {Object.entries(result.latest_weights).sort((a, b) => b[1] - a[1]).map(([t, w]) => (
                    <span key={t} className="badge mono">{t} <span className={w < 0 ? "down" : ""} style={{ marginLeft: 6 }}>{pct(w, 1, false)}</span></span>
                  ))}
                  {Object.keys(result.latest_weights).length === 0 && <span className="muted">All cash.</span>}
                </div>
              </div>
              <div className="notice">
                <strong>Read this before trusting the numbers.</strong> The universe is today&apos;s index members, so stocks that
                failed or were removed are missing (survivorship bias): stock-picking results look better than they would have been.
                {result.blocked_trades > 0 && <> {result.blocked_trades} wanted trades were skipped because the stock had no price that day.</>}
                {Object.keys(result.excluded).length > 0 && <> Excluded for bad data: {Object.entries(result.excluded).map(([t, c]) => `${t} (${c})`).join(", ")}.</>}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
