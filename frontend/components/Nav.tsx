"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { clearCredentials } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/backups", label: "Backups" },
  { href: "/storage", label: "Storage" },
  { href: "/dr-lab", label: "DR Lab" },
  { href: "/incident", label: "Operations Center" },
];

export default function Nav() {
  const pathname = usePathname();
  const [clock, setClock] = useState<string>("");

  useEffect(() => {
    const tick = () => setClock(new Date().toLocaleTimeString());
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <nav className="flex flex-col gap-3 border-b border-border bg-surface px-4 py-3 sm:px-6">
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <span className="h-2 w-2 shrink-0 rounded-full bg-accent" aria-hidden />
          <span className="truncate font-semibold text-text">Atlas Ops · OracleResilience</span>
          <span className="hidden truncate font-mono text-xs text-dim sm:inline">
            · Oracle 23ai · FREEPDB1
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <span className="hidden font-mono text-xs text-dim md:inline">{clock}</span>
          <button
            onClick={() => {
              clearCredentials();
              window.location.reload();
            }}
            className="rounded border border-border-strong px-2.5 py-1 text-xs text-muted transition-colors hover:border-accent hover:text-text"
          >
            Sign out
          </button>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        {LINKS.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            aria-current={pathname === link.href ? "page" : undefined}
            className={`text-sm transition-colors ${
              pathname === link.href ? "text-accent-text" : "text-muted hover:text-text"
            }`}
          >
            {link.label}
          </Link>
        ))}
      </div>
    </nav>
  );
}
