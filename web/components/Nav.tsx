"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import CommandPalette from "./CommandPalette";
import styles from "./Nav.module.css";

const LINKS = [
  { href: "/", label: "Watchlist" },
  { href: "/compare", label: "Compare" },
  { href: "/macro", label: "Macro" },
  { href: "/lab", label: "Backtest Lab" },
  { href: "/results", label: "Results" },
  { href: "/data", label: "Data" },
];

export default function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);

  // Cmd+K / Ctrl+K or "/" opens the ticker search from anywhere.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/security") : path.startsWith(href));

  return (
    <>
      <header className={styles.nav}>
        <div className={styles.inner}>
          <Link href="/" className={styles.brand} aria-label="Research Terminal home">
            <span className={styles.mark} aria-hidden>RT</span>
            <span>Research Terminal</span>
          </Link>
          <nav className={styles.links} aria-label="Main">
            {LINKS.map((l) => (
              <Link key={l.href} href={l.href} className={styles.link} aria-current={active(l.href) ? "page" : undefined}>
                {l.label}
              </Link>
            ))}
          </nav>
          <button className={styles.search} onClick={() => setOpen(true)} aria-label="Search tickers (Command K)">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
              <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
            </svg>
            <span className={styles.searchText}>Search ticker…</span>
            <kbd className={styles.kbd}>⌘K</kbd>
          </button>
        </div>
      </header>
      {open && <CommandPalette onClose={() => setOpen(false)} />}
    </>
  );
}
