"use client";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Panel, Stat, EmptyState, ErrorState, LoadingPanel, ProgressBar } from "@/components/Panel";

type FreshVerification = {
  ran_at: string;
  verified: number;
  mismatches: number;
  missing: number;
  untracked: number;
  total_checked: number;
  ok: boolean;
} | null;
type ManifestEntry = { sha256: string; size_bytes: number; synced_at: string; verified: boolean };
type SecondaryManifest = { available: boolean; fresh_verification: FreshVerification } & Record<
  string,
  ManifestEntry | boolean | FreshVerification
>;
type PrimarySize = { available: boolean; total_bytes: number; piece_count: number };
type Coverage = {
  primary_piece_count: number;
  covered_count: number;
  missing_from_secondary: string[];
  secondary_only_count: number;
  secondary_only_bytes: number;
  fully_covered: boolean;
};
type DiskSpace = {
  total_bytes: number;
  used_bytes: number;
  free_bytes: number;
  level: "ok" | "warn" | "critical";
  warn_threshold_bytes: number;
  critical_threshold_bytes: number;
};

function gb(bytes: number) {
  return (bytes / 1024 / 1024 / 1024).toFixed(2) + " GB";
}

export default function StoragePage() {
  const [manifest, setManifest] = useState<SecondaryManifest | null>(null);
  const [primary, setPrimary] = useState<PrimarySize | null>(null);
  const [coverage, setCoverage] = useState<Coverage | null>(null);
  const [disk, setDisk] = useState<DiskSpace | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiFetch<SecondaryManifest>("/api/storage/secondary"),
      apiFetch<PrimarySize>("/api/storage/primary-size"),
      apiFetch<Coverage>("/api/storage/coverage"),
      apiFetch<DiskSpace>("/api/storage/disk"),
    ])
      .then(([m, p, c, d]) => {
        setManifest(m);
        setPrimary(p);
        setCoverage(c);
        setDisk(d);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">Storage</h1>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <LoadingPanel />
          <LoadingPanel />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">Storage</h1>
        <ErrorState message={error} onRetry={load} />
      </div>
    );
  }

  const pieces = manifest
    ? (Object.entries(manifest).filter(([k]) => k !== "available" && k !== "fresh_verification") as [
        string,
        ManifestEntry,
      ][])
    : [];
  const totalSecondaryBytes = pieces.reduce((sum, [, v]) => sum + v.size_bytes, 0);
  const verifiedCount = pieces.filter(([, v]) => v.verified).length;
  const fresh = manifest?.fresh_verification ?? null;

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-text">Storage</h1>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Panel title="Primary — RMAN catalog" live>
          {primary?.available ? (
            <div className="space-y-2">
              <Stat label="Total size" value={gb(primary.total_bytes)} />
              <Stat label="Backup pieces" value={primary.piece_count} />
            </div>
          ) : (
            <EmptyState message="No data available." />
          )}
        </Panel>

        <Panel title="Secondary copy — SHA-256">
          {manifest?.available ? (
            <div className="space-y-2">
              <Stat label="Total size" value={gb(totalSecondaryBytes)} />
              <Stat label="Verified at sync time" value={`${verifiedCount} / ${pieces.length}`} />
            </div>
          ) : (
            <EmptyState message="No data available — secondary sync has not run yet." />
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Panel title="Backup coverage" live>
          {coverage && coverage.primary_piece_count > 0 ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted">Primary pieces with a verified secondary copy</span>
                <span className="font-mono tabular text-text">
                  {coverage.covered_count} / {coverage.primary_piece_count}
                </span>
              </div>
              <ProgressBar
                pct={(coverage.covered_count / coverage.primary_piece_count) * 100}
                tone={coverage.fully_covered ? "ok" : "warn"}
              />
              <p className="text-xs text-muted">
                {coverage.fully_covered
                  ? "Every backup piece RMAN's catalog currently considers valid has a verified copy in secondary. This is not a guarantee the full recovery window is coverable — see note below."
                  : `${coverage.missing_from_secondary.length} piece(s) RMAN currently considers valid have no secondary copy yet: ${coverage.missing_from_secondary.join(", ")}.`}
              </p>
              {coverage.secondary_only_count > 0 && (
                <p className="text-xs text-dim">
                  Secondary also holds {coverage.secondary_only_count} piece(s) ({gb(coverage.secondary_only_bytes)})
                  with no catalog trace on primary. <strong>Not retention candidates</strong> — an
                  isolated recovery-chain test proved several of these are real, intact, still-needed
                  backups RMAN&apos;s own catalog has simply lost track of (see{" "}
                  <code className="font-mono">docs/runbooks/12-uncataloged-pieces-investigation.md</code>).
                  Retention decisions now come only from RMAN&apos;s own <code className="font-mono">REPORT OBSOLETE</code>{" "}
                  (<code className="font-mono">scripts/backup/retention_secondary.py</code>, dry-run by
                  default, zero candidates right now).
                </p>
              )}
              <p className="text-xs text-dim">
                Coverage measures piece-presence only — it is not proof the full 7-day recovery
                window is actually coverable (a required piece that was never backed up at all
                would never appear as &quot;missing&quot; here either).
              </p>
            </div>
          ) : (
            <EmptyState message="No primary pieces in RMAN's catalog yet." />
          )}
        </Panel>

        <Panel title="Host disk space (secondary volume)" live>
          {disk ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted">Free</span>
                <span className="font-mono tabular text-text">{gb(disk.free_bytes)} / {gb(disk.total_bytes)}</span>
              </div>
              <ProgressBar
                pct={(disk.used_bytes / disk.total_bytes) * 100}
                tone={disk.level === "critical" ? "crit" : disk.level === "warn" ? "warn" : "ok"}
              />
              <p className={`text-xs ${disk.level === "ok" ? "text-muted" : disk.level === "warn" ? "text-warn" : "text-crit-text"}`}>
                {disk.level === "critical"
                  ? `Critical: under ${gb(disk.critical_threshold_bytes)} free. The next backup job may fail mid-write — free space or run secondary retention now.`
                  : disk.level === "warn"
                    ? `Warning: under ${gb(disk.warn_threshold_bytes)} free. Plan to free space before the next Level 0.`
                    : "Sufficient free space for upcoming backup jobs."}
              </p>
            </div>
          ) : (
            <EmptyState message="No data available." />
          )}
        </Panel>
      </div>

      <Panel title="Fresh integrity re-verification" recordedAt={fresh?.ran_at}>
        {fresh ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted">Independent re-hash of every file on disk, matched against the manifest</span>
              <span className={`font-mono tabular ${fresh.ok ? "text-ok" : "text-crit-text"}`}>
                {fresh.verified} / {fresh.total_checked} matched
              </span>
            </div>
            {!fresh.ok && (
              <p className="text-xs text-crit-text">
                {fresh.mismatches} mismatch(es), {fresh.missing} missing, {fresh.untracked} untracked file(s) found.
              </p>
            )}
            <p className="text-xs text-dim">
              This is distinct from the &quot;verified at sync time&quot; count above, which only reflects the
              checksum computed once when each piece was first copied — run{" "}
              <code className="font-mono">scripts/backup/verify_secondary.sh</code> to refresh this.
            </p>
          </div>
        ) : (
          <EmptyState message="No fresh re-verification has been run yet — scripts/backup/verify_secondary.sh has never executed." />
        )}
      </Panel>

      <Panel title="Secondary copy manifest">
        {pieces.length === 0 ? (
          <EmptyState message="No pieces synced yet." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-muted">
                  <th className="pb-2 font-normal">Piece</th>
                  <th className="pb-2 font-normal">Size</th>
                  <th className="pb-2 font-normal">Synced at</th>
                  <th className="pb-2 font-normal">Verified</th>
                </tr>
              </thead>
              <tbody>
                {pieces.map(([name, v]) => (
                  <tr key={name} className="border-t border-border">
                    <td className="py-2 font-mono text-xs text-dim">{name}</td>
                    <td className="py-2 font-mono tabular">{(v.size_bytes / 1024 / 1024).toFixed(1)} MB</td>
                    <td className="py-2 font-mono text-muted">{v.synced_at}</td>
                    <td className="py-2">
                      <span className={v.verified ? "text-ok" : "text-crit-text"}>
                        {v.verified ? "Verified" : "Unverified"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
