// Number formatting. Missing values always render as an em dash, never 0.
const DASH = "—";

export const pct = (v: number | null | undefined, digits = 1, signed = true) =>
  v == null || !Number.isFinite(v) ? DASH : `${signed && v > 0 ? "+" : ""}${(v * 100).toFixed(digits)}%`;

export const num = (v: number | null | undefined, digits = 2) =>
  v == null || !Number.isFinite(v) ? DASH : v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const compact = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? DASH : Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 }).format(v);

/** CSS class for the sign of a return. */
export const signClass = (v: number | null | undefined) => (v == null || v === 0 ? "" : v > 0 ? "up" : "down");
