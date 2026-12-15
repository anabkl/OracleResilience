"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { clearCredentials } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/backups", label: "Backups" },
  { href: "/storage", label: "Storage" },
  { href: "/dr-lab", label: "DR Lab" },
];

export default function Nav() {
  const pathname = usePathname();
  return (
    <nav className="flex items-center justify-between border-b border-slate-800 bg-slate-900 px-6 py-3">
      <div className="flex items-center gap-6">
        <span className="font-semibold text-slate-100">OracleResilience</span>
        {LINKS.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className={`text-sm ${
              pathname === link.href
                ? "text-sky-400"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {link.label}
          </Link>
        ))}
      </div>
      <button
        onClick={() => {
          clearCredentials();
          window.location.reload();
        }}
        className="text-sm text-slate-500 hover:text-slate-300"
      >
        Sign out
      </button>
    </nav>
  );
}
