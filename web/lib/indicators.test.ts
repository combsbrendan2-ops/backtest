// Tests for technical indicators. Run: npm test  (Node's built-in test runner)
import { test } from "node:test";
import assert from "node:assert/strict";
import { sma, ema, rsi, macd, bollinger, rebase } from "./indicators.ts";

const close = (n: number[]) => n;
const near = (a: number | null, b: number, eps = 1e-9) => assert.ok(a !== null && Math.abs(a - b) < eps, `${a} != ${b}`);

test("sma averages the last n values and is null before n", () => {
  const out = sma(close([1, 2, 3, 4, 5]), 3);
  assert.deepEqual(out.slice(0, 2), [null, null]);
  near(out[2], 2); near(out[4], 4);
});

test("ema seeds with the sma then weights recent values more", () => {
  const out = ema([1, 2, 3, 4, 5], 3); // k = 2/(3+1) = 0.5
  near(out[2], 2);            // seed = sma of first 3
  near(out[3], 4 * 0.5 + 2 * 0.5); // 3
  near(out[4], 5 * 0.5 + 3 * 0.5); // 4
});

test("rsi is 100 when prices only rise and 0 when they only fall", () => {
  const up = Array.from({ length: 30 }, (_, i) => 100 + i);
  const down = Array.from({ length: 30 }, (_, i) => 100 - i);
  near(rsi(up, 14).at(-1)!, 100);
  near(rsi(down, 14).at(-1)!, 0);
  assert.equal(rsi(up, 14)[13], null); // needs 14 changes first
});

test("macd line is ema(12) - ema(26), histogram is line - signal", () => {
  const prices = Array.from({ length: 60 }, (_, i) => 100 + Math.sin(i / 3) * 5 + i * 0.2);
  const m = macd(prices);
  const e12 = ema(prices, 12), e26 = ema(prices, 26);
  near(m.line.at(-1)!, e12.at(-1)! - e26.at(-1)!);
  near(m.histogram.at(-1)!, m.line.at(-1)! - m.signal.at(-1)!);
});

test("bollinger bands are sma +/- k population standard deviations", () => {
  const b = bollinger([2, 4, 4, 4, 5, 5, 7, 9], 8, 2); // classic example: mean 5, sd 2
  near(b.middle.at(-1)!, 5); near(b.upper.at(-1)!, 9); near(b.lower.at(-1)!, 1);
});

test("rebase sets the first value to 100", () => {
  assert.deepEqual(rebase([50, 75, 100]), [100, 150, 200]);
});
