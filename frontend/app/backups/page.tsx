"use client";
import { useEffect, useState, useCallback } from "react";
import { apiFetch } from "@/lib/api";
import { Panel, StatusPill, EmptyState, ErrorState, LoadingPanel } from "@/components/Panel";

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
const JOB_LABELS: Record<string, string> = {
  archivelog: "Archive redo logs",
  level1_differential: "Level 1 differential",
  level1_cumulative: "Level 1 cumulative",
  level0: "Level 0 full baseline",
};

function mb(bytes: number) {
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

export default function BackupsPage() {
  const [history, setHistory] = useState<JobHistoryEntry[]>([]);
  const [recent, setRecent] = useState<JobRun[]>([]);
  const [triggering, setTriggering] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setError(null);
    apiFetch<JobHistoryEntry[]>("/api/backups/history")
      .then((h) => {
        setHistory(h);
        setLoading(false);
      })
      .catch((e) => {
        setError(e.message);
        setLoading(false);
      });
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
      <h1 className="text-xl font-semibold text-text">Backups</h1>

      <Panel title="Trigger a backup job">
        <p className="mb-4 text-sm text-muted">
          Runs <code className="font-mono text-dim">scripts/backup/run_backup_job.sh</code> for
          real against the production database (preflight → RMAN → crosscheck → secondary sync → job history →
          notification). Only these four fixed job types can ever be triggered — never arbitrary
          RMAN or shell input.
        </p>
        <div className="flex flex-wrap gap-3">
          {JOB_TYPES.map((jt) => (
            <button
              key={jt}
              onClick={() => trigger(jt)}
              disabled={triggering !== null}
              className="rounded border border-border-strong px-3 py-1.5 text-sm font-medium text-text transition-colors hover:border-accent hover:text-accent-text-text disabled:cursor-not-allowed disabled:opacity-50"
            >
              {triggering === jt ? "Starting…" : JOB_LABELS[jt]}
            </button>
          ))}
        </div>
        {error && (
          <p className="mt-3 rounded border border-crit-dim bg-crit-dim/10 px-3 py-2 text-sm text-crit-text">
            {error}
          </p>
        )}
      </Panel>

      <Panel title="Jobs triggered this session" live>
        {recent.length === 0 ? (
          <EmptyState message="No jobs triggered yet this session." />
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted">
                <th className="pb-2 font-normal">Type</th>
                <th className="pb-2 font-normal">Status</th>
                <th className="pb-2 font-normal">Started</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.run_id} className="border-t border-border">
                  <td className="py-2 font-mono">{r.job_type}</td>
                  <td className="py-2">
                    <StatusPill status={r.status} />
                  </td>
                  <td className="py-2 font-mono text-muted">
                    {new Date(r.started_at * 1000).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <Panel title="Job history" recordedAt="evidence/metrics/job_history.jsonl">
        {loading ? (
          <LoadingPanel />
        ) : error && history.length === 0 ? (
          <ErrorState message={error} onRetry={load} />
        ) : history.length === 0 ? (
          <EmptyState message="No backup jobs have run yet." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-muted">
                  <th className="pb-2 font-normal">Job</th>
                  <th className="pb-2 font-normal">Recorded</th>
                  <th className="pb-2 font-normal">Duration</th>
                  <th className="pb-2 font-normal">Backup</th>
                  <th className="pb-2 font-normal">Sync</th>
                  <th className="pb-2 font-normal">Overall</th>
                  <th className="pb-2 font-normal">Bytes added</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.job_id} className="border-t border-border">
                    <td className="py-2 font-mono">{h.job_type}</td>
                    <td className="py-2 font-mono text-muted">{h.recorded_at}</td>
                    <td className="py-2 font-mono tabular">{(h.duration_ms / 1000).toFixed(1)}s</td>
                    <td className="py-2">
                      <StatusPill status={h.backup_status} />
                    </td>
                    <td className="py-2">
                      <StatusPill status={h.sync_status} />
                    </td>
                    <td className="py-2">
                      <StatusPill status={h.overall_status} />
                    </td>
                    <td className="py-2 font-mono tabular">{mb(h.backup_bytes_added)}</td>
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
