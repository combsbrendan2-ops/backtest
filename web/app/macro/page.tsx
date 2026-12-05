"use client";
// Macro dashboard: a small chart per FRED series, one axis each.
import { useMemo, useState } from "react";
import { useApi, type Point } from "@/lib/api";
import { lastYears, PERIODS, type Period } from "@/lib/range";
import { COLORS } from "@/lib/chart";
import LineChart from "@/components/LineChart";
import { ErrorNotice, Skeleton } from "@/components/States";

type Series = { id: string; label: string; points: Point[] };

export default function MacroPage() {
  const { data, error, loading } = useApi<Series[]>("/api/macro");
  const [period, setPeriod] = useState<Period>("10Y");
  const shown = useMemo(() => (data ?? []).map((s) => ({ ...s, points: lastYears(s.points, period) })), [data, period]);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Macro</h1>
          <p className="page-sub">Federal Reserve Economic Data (FRED). Values as revised today, not as first reported.</p>
        </div>
        <div className="seg" role="group" aria-label="Period">
          {(Object.keys(PERIODS) as Period[]).map((p) => <button key={p} aria-pressed={period === p} onClick={() => setPeriod(p)}>{p}</button>)}
        </div>
      </div>
      {error ? <ErrorNotice message={error} /> : loading ? <Skeleton height={600} /> : (
        <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(420px, 1fr))" }}>
          {shown.map((s) => {
            const last = s.points.at(-1);
            return (
              <div className="card card-pad" key={s.id}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 4 }}>
                  <h2 style={{ fontSize: 14, fontWeight: 500, margin: 0 }}>{s.label}</h2>
                  <span className="badge mono">{s.id}</span>
                </div>
                <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 8 }}>
                  <span className="mono" style={{ fontSize: 22, fontWeight: 500 }}>{last ? last.value.toFixed(2) : "—"}</span>
                  <span className="faint mono" style={{ fontSize: 12 }}>{last?.time}</span>
                </div>
                <LineChart height={180} baseline={s.id === "T10Y2Y" ? 0 : undefined} series={[{ id: s.id, label: s.id, color: COLORS.s1, data: s.points }]} />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
