import { pct, signClass } from "@/lib/format";

/** A signed percentage, colored by sign (the +/- sign carries meaning too). */
export default function Pct({ v, digits = 1 }: { v: number | null | undefined; digits?: number }) {
  return <span className={`num ${signClass(v)}`}>{pct(v, digits)}</span>;
}
