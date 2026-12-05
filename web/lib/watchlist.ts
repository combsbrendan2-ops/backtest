"use client";
// The user's watchlist, saved in the browser (localStorage).
import { useCallback, useEffect, useState } from "react";

const KEY = "rt.watchlist";
export const DEFAULT_WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "XOM"];

export function useWatchlist() {
  const [list, setList] = useState<string[]>(DEFAULT_WATCHLIST);
  useEffect(() => {
    const saved = localStorage.getItem(KEY);
    if (saved) setList(JSON.parse(saved));
  }, []);
  const save = (next: string[]) => { setList(next); localStorage.setItem(KEY, JSON.stringify(next)); };
  const toggle = useCallback(
    (t: string) => save(list.includes(t) ? list.filter((x) => x !== t) : [...list, t]),
    [list],
  );
  return { list, toggle, has: (t: string) => list.includes(t) };
}
