"use client";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Panel, Stat, EmptyState, ErrorState, LoadingPanel, ProgressBar } from "@/components/Panel";

type ManifestEntry = { sha256: string; size_bytes: number; synced_at: string; verified: boolean };
type SecondaryManifest = { available: boolean } & Record<string, ManifestEntry | boolean>;
type PrimarySize = { available: boolean; total_bytes: number; piece_count: number };

function gb(bytes: number) {
  return (bytes / 1024 / 1024 / 1024).toFixed(2) + " GB";
}

export default function StoragePage() {
  const [manifest, setManifest] = useState<SecondaryManifest | null>(null);
  const [primary, setPrimary] = useState<PrimarySize | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiFetch<SecondaryManifest>("/api/storage/secondary"),
      apiFetch<PrimarySize>("/api/storage/primary-size"),
    ])
      .then(([m, p]) => {
        setManifest(m);
        setPrimary(p);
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
    ? (Object.entries(manifest).filter(([k]) => k !== "available") as [string, ManifestEntry][])
    : [];
  const totalSecondaryBytes = pieces.reduce((sum, [, v]) => sum + v.size_bytes, 0);
  const verifiedCount = pieces.filter(([, v]) => v.verified).length;
  const parity = primary?.available && totalSecondaryBytes > 0
    ? Math.round((totalSecondaryBytes / primary.total_bytes) * 100)
    : null;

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

        <Panel title="Secondary copy — SHA-256 verified">
          {manifest?.available ? (
            <div className="space-y-2">
              <Stat label="Total size" value={gb(totalSecondaryBytes)} />
              <Stat label="Pieces verified" value={`${verifiedCount} / ${pieces.length}`} />
            </div>
          ) : (
            <EmptyState message="No data available — secondary sync has not run yet." />
          )}
        </Panel>
      </div>

      {parity !== null && (
        <Panel title="Primary / secondary parity">
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted">Secondary total as a share of primary total</span>
              <span className="font-mono tabular text-text">{parity}%</span>
            </div>
            <ProgressBar pct={Math.min(parity, 100)} tone={parity < 90 ? "warn" : "ok"} />
            <p className="text-xs text-muted">
              {parity < 90
                ? "Secondary is smaller than primary — some current pieces may not be synced yet."
                : parity > 100
                  ? "Secondary is larger than primary: it retains every piece ever synced, including ones RMAN's live catalog has since superseded or expired. Not a gap — if anything, a candidate for secondary-side retention cleanup."
                  : "Secondary matches primary."}
            </p>
          </div>
        </Panel>
      )}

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
