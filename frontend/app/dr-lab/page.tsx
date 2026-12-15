"use client";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Panel, Stat, ErrorState, LoadingPanel } from "@/components/Panel";

type Scenario = {
  id: string;
  name: string;
  procedure: string;
  rman_seconds?: number;
  recovery_env_startup_seconds?: number;
  total_recovery_seconds?: number;
  total_recovery_note?: string;
  rto_seconds: number;
  rto_measurement_source: string;
  within_rto_target: boolean;
  data_loss: string;
  finding: string;
  evidence_log: string;
};
type RpoMeasurement = {
  measured_at: string;
  marker_to_protected_latency_seconds: number;
  marker_measurement_note: string;
  cron_only_gap_stats_seconds: { sample_size: number; max_gap_minutes?: number; note?: string };
  cron_only_gap_note: string;
  worst_case_rpo_minutes: number | null;
  worst_case_rpo_note: string;
} | null;
type DrLabResults = {
  available: boolean;
  message?: string;
  executed_at?: string;
  target?: string;
  rto_target_minutes?: number;
  rpo_target_minutes?: number;
  rpo_measurement: RpoMeasurement;
  scenarios?: Scenario[];
};

export default function DrLabPage() {
  const [data, setData] = useState<DrLabResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    apiFetch<DrLabResults>("/api/dr-lab/scenarios")
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">DR Lab</h1>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <LoadingPanel />
          <LoadingPanel />
          <LoadingPanel />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-6">
        <h1 className="text-xl font-semibold text-text">DR Lab</h1>
        <ErrorState message={error} onRetry={load} />
      </div>
    );
  }

  if (!data?.available) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-text">DR Lab</h1>
        <p className="text-sm text-muted">{data?.message ?? "No data available."}</p>
      </div>
    );
  }

  const maxRto = Math.max(...(data.scenarios?.map((s) => s.rto_seconds) ?? [1]));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-text">DR Lab — executed results</h1>
        <p className="mt-1 text-sm text-muted">
          Executed against {data.target}. Never re-triggered from this dashboard — a real disaster
          recovery scenario requires stopping oracle-free and standing up the isolated recovery
          sandbox, done deliberately and supervised, not by a button click.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Panel title="RTO — recovery time objective" recordedAt={data.executed_at}>
          <Stat label="Target" value={`≤ ${data.rto_target_minutes} min`} />
          <div className="mt-3 space-y-2">
            {data.scenarios?.map((s) => (
              <div key={s.id} className="flex items-center justify-between text-sm">
                <span className="text-muted">Scenario {s.id}</span>
                <span className={s.within_rto_target ? "font-mono tabular text-ok" : "font-mono tabular text-crit-text"}>
                  {s.rto_seconds}s
                </span>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="RPO — recovery point objective" recordedAt={data.executed_at}>
          <div className="flex items-baseline justify-between">
            <Stat label="Target" value={`≤ ${data.rpo_target_minutes} min`} />
            <Stat
              label="Marker-to-protected (measured)"
              value={
                data.rpo_measurement
                  ? `${data.rpo_measurement.marker_to_protected_latency_seconds.toFixed(1)}s`
                  : "Not measured"
              }
            />
          </div>
          {data.rpo_measurement ? (
            <div className="mt-3 space-y-2 text-sm text-muted">
              <p>{data.rpo_measurement.marker_measurement_note}</p>
              <div className="flex items-baseline justify-between border-t border-line pt-2">
                <span>Worst-case RPO (live cron gaps)</span>
                <span className="font-mono tabular text-text">
                  {data.rpo_measurement.worst_case_rpo_minutes !== null
                    ? `${data.rpo_measurement.worst_case_rpo_minutes.toFixed(1)} min`
                    : "Not yet measurable"}
                </span>
              </div>
              <p className="text-xs text-dim">{data.rpo_measurement.cron_only_gap_note}</p>
            </div>
          ) : (
            <p className="mt-3 text-sm text-muted">
              No real RPO measurement yet — run <code className="font-mono">scripts/data/measure_rpo.sh</code>.
            </p>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {data.scenarios?.map((s) => (
          <Panel key={s.id} title={`Scenario ${s.id} — ${s.name}`} recordedAt={data.executed_at}>
            <div className="space-y-3">
              <div>
                <div className="text-xs text-muted">Measured RTO</div>
                <div className="mt-0.5 flex items-baseline gap-2">
                  <span className={`font-mono text-2xl font-semibold tabular ${s.within_rto_target ? "text-ok" : "text-crit-text"}`}>
                    {s.rto_seconds}s
                  </span>
                  <span className="text-xs text-muted">
                    {s.within_rto_target ? "within target" : "over target"}
                  </span>
                </div>
                <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-surface-raised">
                  <div
                    className={`h-full ${s.within_rto_target ? "bg-ok" : "bg-crit"}`}
                    style={{ width: `${(s.rto_seconds / maxRto) * 100}%` }}
                  />
                </div>
              </div>
              {s.total_recovery_seconds !== undefined && (
                <div className="grid grid-cols-2 gap-2 rounded border border-border-strong bg-surface-raised p-2">
                  <Stat label="RMAN execution time" value={`${s.rman_seconds}s`} />
                  <Stat label="Total recovery time" value={`${s.total_recovery_seconds}s`} />
                  {s.total_recovery_note && (
                    <p className="col-span-2 text-xs text-dim">{s.total_recovery_note}</p>
                  )}
                </div>
              )}
              <Stat label="Data loss" value={s.data_loss} mono={false} />
              <div>
                <div className="mb-1 text-xs text-muted">Procedure</div>
                <p className="text-sm text-text">{s.procedure}</p>
              </div>
              <div>
                <div className="mb-1 text-xs text-muted">Finding</div>
                <p className="text-sm text-text">{s.finding}</p>
              </div>
              <div className="font-mono text-xs text-dim">{s.evidence_log}</div>
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
