"use client";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Card, Stat } from "@/components/Card";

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

  useEffect(() => {
    apiFetch<SecondaryManifest>("/api/storage/secondary")
      .then(setManifest)
      .catch((e) => setError(e.message));
    apiFetch<PrimarySize>("/api/storage/primary-size")
      .then(setPrimary)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-red-400">{error}</p>;

  const pieces = manifest
    ? (Object.entries(manifest).filter(([k]) => k !== "available") as [string, ManifestEntry][])
    : [];
  const totalSecondaryBytes = pieces.reduce((sum, [, v]) => sum + v.size_bytes, 0);
  const verifiedCount = pieces.filter(([, v]) => v.verified).length;

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Storage</h1>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card title="Primary (RMAN catalog, V$BACKUP_PIECE)">
          {primary?.available ? (
            <div className="space-y-2">
              <Stat label="Total size" value={gb(primary.total_bytes)} />
              <Stat label="Backup pieces" value={primary.piece_count} />
            </div>
          ) : (
            <p className="text-sm text-slate-500">No data available.</p>
          )}
        </Card>

        <Card title="Secondary copy (backups/secondary, SHA-256 verified)">
          {manifest?.available ? (
            <div className="space-y-2">
              <Stat label="Total size" value={gb(totalSecondaryBytes)} />
              <Stat label="Pieces" value={`${verifiedCount} / ${pieces.length} verified`} />
            </div>
          ) : (
            <p className="text-sm text-slate-500">No data available — secondary sync has not run yet.</p>
          )}
        </Card>
      </div>

      <Card title="Secondary copy manifest">
        {pieces.length === 0 ? (
          <p className="text-sm text-slate-500">No pieces synced yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="pb-2">Piece</th>
                <th className="pb-2">Size</th>
                <th className="pb-2">Synced at</th>
                <th className="pb-2">Verified</th>
              </tr>
            </thead>
            <tbody>
              {pieces.map(([name, v]) => (
                <tr key={name} className="border-t border-slate-800">
                  <td className="py-2 font-mono text-xs">{name}</td>
                  <td className="py-2">{(v.size_bytes / 1024 / 1024).toFixed(1)} MB</td>
                  <td className="py-2">{v.synced_at}</td>
                  <td className="py-2">{v.verified ? "✓" : "✗"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
