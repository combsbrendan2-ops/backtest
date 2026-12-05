"use client";
// Ticker search overlay (Cmd+K). Type a ticker or company name, Enter to open.
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useApi, type UniverseRow } from "@/lib/api";
import styles from "./CommandPalette.module.css";

export default function CommandPalette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const { data } = useApi<UniverseRow[]>("/api/universe");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    input.current?.focus();
    return () => previous?.focus(); // give focus back when closed
  }, []);

  // Exact ticker matches first, then ticker prefix, then name contains.
  const results = useMemo(() => {
    const q = query.trim().toUpperCase();
    const rows = data ?? [];
    if (!q) return rows.slice(0, 8);
    const score = (r: UniverseRow) =>
      r.ticker === q ? 0 : r.ticker.startsWith(q) ? 1 : (r.name ?? "").toUpperCase().includes(q) ? 2 : 9;
    return rows.filter((r) => score(r) < 9).sort((a, b) => score(a) - score(b) || a.ticker.localeCompare(b.ticker)).slice(0, 8);
  }, [data, query]);

  const go = (ticker: string) => { router.push(`/security/${ticker}`); onClose(); };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") onClose();
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter" && results[active]) go(results[active].ticker);
    else if (e.key === "Tab") e.preventDefault(); // keep focus inside the dialog
  };

  return (
    <div className={styles.backdrop} onMouseDown={onClose}>
      <div className={styles.dialog} role="dialog" aria-modal="true" aria-label="Search tickers" onMouseDown={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <input
          ref={input} className={styles.input} placeholder="Search by ticker or company…" value={query}
          onChange={(e) => { setQuery(e.target.value); setActive(0); }}
          aria-label="Ticker or company" role="combobox" aria-expanded="true" aria-controls="palette-list"
        />
        <ul id="palette-list" className={styles.list} role="listbox">
          {results.map((r, i) => (
            <li key={r.ticker} role="option" aria-selected={i === active} className={styles.item}
              onMouseEnter={() => setActive(i)} onClick={() => go(r.ticker)}>
              <span className={`mono ${styles.ticker}`}>{r.ticker}</span>
              <span className={styles.name}>{r.name ?? ""}</span>
              <span className={styles.sector}>{r.sector ?? ""}</span>
            </li>
          ))}
          {data && results.length === 0 && <li className={styles.empty}>No ticker matches “{query}”.</li>}
        </ul>
        <div className={styles.footer}><kbd>↑↓</kbd> move <kbd>↵</kbd> open <kbd>esc</kbd> close</div>
      </div>
    </div>
  );
}
