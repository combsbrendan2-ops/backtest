"use client";
// Compare any ticker against SPY (or another ticker): growth of 100,
// relative strength, and rolling beta / correlation.
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { useApi } from "@/lib/api";
import { lastYears, PERIODS, rebasePoints, type Period } from "@/lib/range";
import { COLORS } from "@/lib/chart";
import { num } from "@/lib/format";
import LineChart from "@/components/LineChart";
import { ErrorNotice, Skeleton } from "@/components/States";
import Pct from "@/components/Pct";

type ComparePoint = { time: string; a: number; b: number; relative: number; beta: number | null; corr: number | null };

function ComparePage() {
  const params = useSearchParams();
  const router = useRouter();
  const ticker = (params.get("ticker") ?? "QQQ").toUpperCase();
  const vs = (params.get("vs") ?? "SPY").toUpperCase();
  const [window, setWindow] = useState(63);
  const [period, setPeriod] = useState<Period>("5Y");
  const [draft, setDraft] = useState({ ticker, vs });
  const { data, error, loading } = useApi<{ points: ComparePoint[] }>(`/api/compare/${ticker}?vs=${vs}&window=${window}`);

  const view = useMemo(() => lastYears(data?.points ?? [], period), [data, period]);
  const series = useMemo(() => {
    const pick = (k: keyof ComparePoint) => view.filter((p) => p[k] != null).map((p) => ({ time: p.time, value: p[k] as number }));
    return { a: rebasePoints(pick("a")), b: rebasePoints(pick("b")), rel: rebasePoints(pick("relative")), beta: pick("beta"), corr: pick("corr") };
  }, [view]);

  const totalA = series.a.length ? series.a.at(-1)!.value / 100 - 1 : null;
  const totalB = series.b.length ? series.b.at(-1)!.value / 100 - 1 : null;
  const submit = (e: React.FormEvent) => { e.preventDefault(); router.push(`/compare?ticker=${draft.ticker.toUpperCase()}&vs=${draft.vs.toUpperCase()}`); };

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Compare</h1>
          <p className="page-sub">Growth of 100 with dividends reinvested, relative strength, and rolling risk.</p>
        </div>
        <form onSubmit={submit} style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
          <div><label className="label" htmlFor="t">Ticker</label><input id="t" className="input mono" style={{ width: 100 }} value={draft.ticker} onChange={(e) => setDraft({ ...draft, ticker: e.target.value })} /></div>
          <div><label className="label" htmlFor="v">Versus</label><input id="v" className="input mono" style={{ width: 100 }} value={draft.vs} onChange={(e) => setDraft({ ...draft, vs: e.target.value })} /></div>
          <button className="btn btn-primary" type="submit">Compare</button>
        </form>
      </div>

      <div style={{ display: "flex", gap: 12, marginBottom: 16, flexWrap: "wrap" }}>
        <div className="seg" role="group" aria-label="Period">
          {(Object.keys(PERIODS) as Period[]).map((p) => <button key={p} aria-pressed={period === p} onClick={() => setPeriod(p)}>{p}</button>)}
        </div>
        <div className="seg" role="group" aria-label="Rolling window">
          {[21, 63, 126, 252].map((w) => <button key={w} aria-pressed={window === w} onClick={() => setWindow(w)}>{w}d window</button>)}
        </div>
      </div>

      {error ? <ErrorNotice message={error} /> : loading ? <Skeleton height={520} /> : (
        <div className="grid">
          <div className="stats">
            <div className="stat"><div className="stat-label">{ticker} return ({period})</div><div className="stat-value"><Pct v={totalA} /></div></div>
            <div className="stat"><div className="stat-label">{vs} return ({period})</div><div className="stat-value"><Pct v={totalB} /></div></div>
            <div className="stat"><div className="stat-label">Difference</div><div className="stat-value"><Pct v={totalA != null && totalB != null ? totalA - totalB : null} /></div></div>
            <div className="stat"><div className="stat-label">Beta ({window}d, latest)</div><div className="stat-value mono">{num(series.beta.at(-1)?.value)}</div></div>
            <div className="stat"><div className="stat-label">Correlation ({window}d, latest)</div><div className="stat-value mono">{num(series.corr.at(-1)?.value)}</div></div>
          </div>
          <div className="card card-pad">
            <h2 className="section-title">Growth of 100</h2>
            <LineChart height={340} baseline={100} format={(v) => v.toFixed(1)} series={[
              { id: "a", label: ticker, color: COLORS.s1, data: series.a },
              { id: "b", label: vs, color: COLORS.s2, data: series.b },
            ]} />
          </div>
          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(380px, 1fr))" }}>
            <div className="card card-pad">
              <h2 className="section-title">Relative strength ({ticker} ÷ {vs}, rising = {ticker} ahead)</h2>
              <LineChart height={220} baseline={100} format={(v) => v.toFixed(1)} series={[{ id: "rel", label: `${ticker} / ${vs}`, color: COLORS.s1, data: series.rel }]} />
            </div>
            <div className="card card-pad">
              <h2 className="section-title">Rolling beta vs {vs}</h2>
              <LineChart height={220} baseline={1} series={[{ id: "beta", label: `Beta (${window}d)`, color: COLORS.s1, data: series.beta }]} />
            </div>
            <div className="card card-pad">
              <h2 className="section-title">Rolling correlation with {vs}</h2>
              <LineChart height={220} baseline={0} series={[{ id: "corr", label: `Correlation (${window}d)`, color: COLORS.s1, data: series.corr }]} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={<div className="page"><Skeleton /></div>}><ComparePage /></Suspense>;
}
