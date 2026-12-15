"use client";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Card, Stat, Badge } from "@/components/Card";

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

  useEffect(() => {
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
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return <p className="text-red-400">Failed to load: {error}</p>;
  }
  if (!db) {
    return <p className="text-slate-400">Loading live status from oracle-free…</p>;
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Overview — live from oracle-free</h1>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card title="Database">
          <div className="space-y-2">
            <Stat label="Name" value={db.database.name} />
            <Stat label="Open mode" value={<Badge status={db.database.open_mode} />} />
            <Stat label="Log mode" value={<Badge status={db.database.log_mode} />} />
            <Stat label="Role" value={db.database.database_role} />
          </div>
        </Card>

        <Card title="Instance">
          <div className="space-y-2">
            <Stat label="Instance" value={db.instance.instance_name} />
            <Stat label="Status" value={<Badge status={db.instance.status} />} />
            <Stat label="Version" value={db.instance.version_full} />
            <Stat label="Archiver" value={db.instance.archiver} />
          </div>
        </Card>

        <Card title="Fast Recovery Area">
          {fra?.configured ? (
            <div className="space-y-2">
              <Stat label="Used" value={`${fra.used_pct}% (${gb(fra.space_used)} / ${gb(fra.space_limit)})`} />
              <Stat label="Files" value={fra.number_of_files} />
            </div>
          ) : (
            <p className="text-sm text-slate-500">No data available.</p>
          )}
        </Card>
      </div>

      <Card title="Pluggable Databases">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="pb-2">Name</th>
              <th className="pb-2">Open mode</th>
              <th className="pb-2">Restricted</th>
            </tr>
          </thead>
          <tbody>
            {pdbs.map((p) => (
              <tr key={p.name} className="border-t border-slate-800">
                <td className="py-2">{p.name}</td>
                <td className="py-2">
                  <Badge status={p.open_mode} />
                </td>
                <td className="py-2">{p.restricted}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="Tablespace usage">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="pb-2">Tablespace</th>
              <th className="pb-2">Size (MB)</th>
            </tr>
          </thead>
          <tbody>
            {tablespaces.map((t) => (
              <tr key={t.tablespace_name} className="border-t border-slate-800">
                <td className="py-2">{t.tablespace_name}</td>
                <td className="py-2">{t.size_mb}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
