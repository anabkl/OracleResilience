"use client";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Panel, Stat, StatusPill, ProgressBar, ErrorState, LoadingPanel } from "@/components/Panel";

type DatabaseStatus = {
  database: { name: string; open_mode: string; log_mode: string; database_role: string };
  instance: { instance_name: string; status: string; version_full: string; archiver: string };
};
type Pdb = { name: string; open_mode: string; restricted: string };
type Fra = {
  configured: boolean;
  name?: string;
  space_limit?: number;
  space_used?: number;
  used_pct?: number;
  number_of_files?: number;
};
type Tablespace = { tablespace_name: string; size_mb: number };

function gb(bytes?: number) {
  if (bytes == null) return "—";
  return (bytes / 1024 / 1024 / 1024).toFixed(2) + " GB";
}

export default function OverviewPage() {
  const [db, setDb] = useState<DatabaseStatus | null>(null);
  const [pdbs, setPdbs] = useState<Pdb[]>([]);
  const [fra, setFra] = useState<Fra | null>(null);
  const [tablespaces, setTablespaces] = useState<Tablespace[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiFetch<DatabaseStatus>("/api/overview/database"),
      apiFetch<Pdb[]>("/api/overview/pdbs"),
      apiFetch<Fra>("/api/overview/fra"),
      apiFetch<Tablespace[]>("/api/overview/tablespaces"),
    ])
      .then(([db, pdbs, fra, tablespaces]) => {
        setDb(db);
        setPdbs(pdbs);
        setFra(fra);
        setTablespaces(tablespaces);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (error) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">Overview</h1>
        <ErrorState message={`Failed to load live status: ${error}`} onRetry={load} />
      </div>
    );
  }

  if (loading || !db) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">Overview</h1>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <LoadingPanel />
          <LoadingPanel />
          <LoadingPanel />
        </div>
      </div>
    );
  }

  const maxTablespace = Math.max(1, ...tablespaces.map((t) => t.size_mb));

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-text">Overview</h1>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Panel title="Database" live>
          <div className="space-y-2">
            <Stat label="Name" value={db.database.name} />
            <Stat label="Open mode" value={<StatusPill status={db.database.open_mode} />} mono={false} />
            <Stat label="Log mode" value={<StatusPill status={db.database.log_mode} />} mono={false} />
            <Stat label="Role" value={db.database.database_role} />
          </div>
        </Panel>

        <Panel title="Instance" live>
          <div className="space-y-2">
            <Stat label="Instance" value={db.instance.instance_name} />
            <Stat label="Status" value={<StatusPill status={db.instance.status} />} mono={false} />
            <Stat label="Version" value={db.instance.version_full} />
            <Stat label="Archiver" value={db.instance.archiver} />
          </div>
        </Panel>

        <Panel title="Fast Recovery Area" live>
          {fra?.configured ? (
            <div className="space-y-3">
              <Stat
                label="Used"
                value={`${fra.used_pct}% · ${gb(fra.space_used)} / ${gb(fra.space_limit)}`}
              />
              <ProgressBar
                pct={fra.used_pct ?? 0}
                tone={(fra.used_pct ?? 0) > 85 ? "crit" : (fra.used_pct ?? 0) > 65 ? "warn" : "ok"}
              />
              <Stat label="Files" value={fra.number_of_files} />
            </div>
          ) : (
            <p className="text-sm text-muted">No data available.</p>
          )}
        </Panel>
      </div>

      <Panel title="Pluggable databases" live>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted">
              <th className="pb-2 font-normal">Name</th>
              <th className="pb-2 font-normal">Open mode</th>
              <th className="pb-2 font-normal">Restricted</th>
            </tr>
          </thead>
          <tbody>
            {pdbs.map((p) => (
              <tr key={p.name} className="border-t border-border">
                <td className="py-2 font-mono">{p.name}</td>
                <td className="py-2">
                  <StatusPill status={p.open_mode} />
                </td>
                <td className="py-2 font-mono text-muted">{p.restricted}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <Panel title="Tablespace usage" live>
        {tablespaces.length === 0 ? (
          <p className="text-sm text-muted">No data available.</p>
        ) : (
          <div className="space-y-2">
            {tablespaces.map((t) => (
              <div key={t.tablespace_name} className="flex items-center gap-3 text-sm">
                <div className="w-40 shrink-0 truncate text-text">{t.tablespace_name}</div>
                <div className="flex-1">
                  <ProgressBar pct={(t.size_mb / maxTablespace) * 100} />
                </div>
                <div className="w-20 shrink-0 text-right font-mono text-muted">{t.size_mb} MB</div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
