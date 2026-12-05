import type { Point } from "./api";

export const PERIODS = { "1Y": 1, "3Y": 3, "5Y": 5, "10Y": 10, MAX: Infinity } as const;
export type Period = keyof typeof PERIODS;

/** Keep only points within the last `years` years of the series. */
export function lastYears<T extends { time: string }>(points: T[], period: Period): T[] {
  const years = PERIODS[period];
  if (!Number.isFinite(years) || points.length === 0) return points;
  const end = new Date(points[points.length - 1].time);
  end.setFullYear(end.getFullYear() - years);
  const cutoff = end.toISOString().slice(0, 10);
  return points.filter((p) => p.time >= cutoff);
}

/** Rebase a list of points so the first value is 100. */
export function rebasePoints(points: Point[]): Point[] {
  if (points.length === 0) return points;
  const first = points[0].value;
  return points.map((p) => ({ time: p.time, value: (p.value / first) * 100 }));
}
