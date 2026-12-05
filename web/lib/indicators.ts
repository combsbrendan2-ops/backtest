// Technical indicators, computed in the browser from closing prices.
// Each returns an array the same length as the input, with null where there
// is not yet enough history (so charts show a gap instead of a made-up value).

export type Num = number | null;

/** Simple moving average of the last n values. */
export function sma(values: number[], n: number): Num[] {
  const out: Num[] = [];
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= n) sum -= values[i - n];
    out.push(i >= n - 1 ? sum / n : null);
  }
  return out;
}

/** Exponential moving average: seeded with the SMA, then
 *  ema[t] = price[t] * k + ema[t-1] * (1 - k),  k = 2 / (n + 1). */
export function ema(values: number[], n: number): Num[] {
  const k = 2 / (n + 1);
  const out: Num[] = new Array(values.length).fill(null);
  if (values.length < n) return out;
  let prev = values.slice(0, n).reduce((a, b) => a + b, 0) / n;
  out[n - 1] = prev;
  for (let i = n; i < values.length; i++) {
    prev = values[i] * k + prev * (1 - k);
    out[i] = prev;
  }
  return out;
}

/** Relative Strength Index (Wilder's smoothing), 0-100. */
export function rsi(values: number[], n = 14): Num[] {
  const out: Num[] = new Array(values.length).fill(null);
  let avgGain = 0, avgLoss = 0;
  for (let i = 1; i < values.length; i++) {
    const change = values[i] - values[i - 1];
    const gain = Math.max(change, 0), loss = Math.max(-change, 0);
    if (i <= n) {
      // First n changes: plain average.
      avgGain += gain / n;
      avgLoss += loss / n;
    } else {
      // After that: Wilder's smoothing.
      avgGain = (avgGain * (n - 1) + gain) / n;
      avgLoss = (avgLoss * (n - 1) + loss) / n;
    }
    if (i >= n) out[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
  }
  return out;
}

/** MACD: line = EMA(fast) - EMA(slow); signal = EMA of the line; histogram = line - signal. */
export function macd(values: number[], fast = 12, slow = 26, signalN = 9) {
  const f = ema(values, fast), s = ema(values, slow);
  const line: Num[] = values.map((_, i) => (f[i] !== null && s[i] !== null ? f[i]! - s[i]! : null));
  const start = line.findIndex((v) => v !== null);
  const signal: Num[] = new Array(values.length).fill(null);
  if (start >= 0) {
    const sig = ema(line.slice(start) as number[], signalN);
    sig.forEach((v, j) => (signal[start + j] = v));
  }
  const histogram: Num[] = line.map((v, i) => (v !== null && signal[i] !== null ? v - signal[i]! : null));
  return { line, signal, histogram };
}

/** Bollinger Bands: SMA(n) +/- k standard deviations (population). */
export function bollinger(values: number[], n = 20, k = 2) {
  const middle = sma(values, n);
  const upper: Num[] = [], lower: Num[] = [];
  for (let i = 0; i < values.length; i++) {
    if (middle[i] === null) { upper.push(null); lower.push(null); continue; }
    const window = values.slice(i - n + 1, i + 1);
    const sd = Math.sqrt(window.reduce((a, v) => a + (v - middle[i]!) ** 2, 0) / n);
    upper.push(middle[i]! + k * sd);
    lower.push(middle[i]! - k * sd);
  }
  return { middle, upper, lower };
}

/** Scale a series so its first value is 100 (for comparing growth). */
export function rebase(values: number[]): number[] {
  return values.map((v) => (v / values[0]) * 100);
}
