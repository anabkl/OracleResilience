"use client";
import { useEffect, useState, useCallback } from "react";
import { apiFetch } from "@/lib/api";
import { Card, Badge } from "@/components/Card";

type JobHistoryEntry = {
  job_id: string;
  job_type: string;
  recorded_at: string;
  duration_ms: number;
  attempts: number;
  backup_status: string;
  sync_status: string;
  overall_status: string;
  backup_bytes_added: number;
};

type JobRun = {
  run_id: string;
  job_type: string;
  status: string;
  started_at: number;
  finished_at: number | null;
  exit_code: number | null;
};

const JOB_TYPES = ["archivelog", "level1_differential", "level1_cumulative", "level0"] as const;

function mb(bytes: number) {
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

export default function BackupsPage() {
  const [history, setHistory] = useState<JobHistoryEntry[]>([]);
  const [recent, setRecent] = useState<JobRun[]>([]);
  const [triggering, setTriggering] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiFetch<JobHistoryEntry[]>("/api/backups/history")
      .then(setHistory)
      .catch((e) => setError(e.message));
    apiFetch<JobRun[]>("/api/backups/jobs/recent")
      .then(setRecent)
      .catch(() => {});
  }, []);

  useEffect(() => {
    load();
    const interval = setInterval(load, 5000);
    return () => clearInterval(interval);
  }, [load]);

  async function trigger(jobType: string) {
    setTriggering(jobType);
    try {
      await apiFetch(`/api/backups/jobs?job_type=${jobType}`, { method: "POST" });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setTriggering(null);
      load();
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Backups</h1>
      {error && <p className="text-red-400">{error}</p>}

      <Card title="Trigger a backup job">
        <p className="mb-3 text-sm text-slate-500">
          Runs scripts/backup/run_backup_job.sh for real against oracle-free (preflight → RMAN
          → crosscheck → secondary sync → job history → notification). Only these four fixed job
          types can ever be triggered — never arbitrary RMAN/shell.
        </p>
        <div className="flex gap-3">
          {JOB_TYPES.map((jt) => (
            <button
              key={jt}
              onClick={() => trigger(jt)}
              disabled={triggering !== null}
              className="rounded bg-sky-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
            >
              {triggering === jt ? "Starting…" : jt}
            </button>
          ))}
        </div>
      </Card>

      <Card title="Jobs triggered this session">
        {recent.length === 0 ? (
          <p className="text-sm text-slate-500">No jobs triggered yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="pb-2">Type</th>
                <th className="pb-2">Status</th>
                <th className="pb-2">Started</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.run_id} className="border-t border-slate-800">
                  <td className="py-2">{r.job_type}</td>
                  <td className="py-2">
                    <Badge status={r.status} />
                  </td>
                  <td className="py-2">{new Date(r.started_at * 1000).toLocaleTimeString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="Job history (evidence/metrics/job_history.jsonl)">
        {history.length === 0 ? (
          <p className="text-sm text-slate-500">No data available.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="pb-2">Job</th>
                <th className="pb-2">Recorded</th>
                <th className="pb-2">Duration</th>
                <th className="pb-2">Backup</th>
                <th className="pb-2">Sync</th>
                <th className="pb-2">Overall</th>
                <th className="pb-2">Bytes added</th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.job_id} className="border-t border-slate-800">
                  <td className="py-2">{h.job_type}</td>
                  <td className="py-2">{h.recorded_at}</td>
                  <td className="py-2">{(h.duration_ms / 1000).toFixed(1)}s</td>
                  <td className="py-2">
                    <Badge status={h.backup_status} />
                  </td>
                  <td className="py-2">
                    <Badge status={h.sync_status} />
                  </td>
                  <td className="py-2">
                    <Badge status={h.overall_status} />
                  </td>
                  <td className="py-2">{mb(h.backup_bytes_added)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
