"use client";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Card, Stat } from "@/components/Card";

type Scenario = {
  id: string;
  name: string;
  procedure: string;
  rto_seconds: number;
  rto_measurement_source: string;
  within_rto_target: boolean;
  data_loss: string;
  finding: string;
  evidence_log: string;
};
type DrLabResults = {
  available: boolean;
  message?: string;
  executed_at?: string;
  target?: string;
  rto_target_minutes?: number;
  rpo_target_minutes?: number;
  scenarios?: Scenario[];
};

export default function DrLabPage() {
  const [data, setData] = useState<DrLabResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DrLabResults>("/api/dr-lab/scenarios")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-red-400">{error}</p>;
  if (!data) return <p className="text-slate-400">Loading…</p>;

  if (!data.available) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold">DR Lab</h1>
        <p className="text-sm text-slate-500">{data.message}</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">DR Lab — executed results</h1>
      <p className="text-sm text-slate-500">
        Executed {data.executed_at} against {data.target}. RTO target: {data.rto_target_minutes}{" "}
        min · RPO target: {data.rpo_target_minutes} min. These scenarios are never re-triggered
        from this dashboard — they require stopping oracle-free and standing up the isolated
        recovery sandbox, done deliberately and supervised, not by a button click.
      </p>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {data.scenarios?.map((s) => (
          <Card key={s.id} title={`Scenario ${s.id} — ${s.name}`}>
            <div className="space-y-3">
              <Stat
                label="Measured RTO"
                value={
                  <span className={s.within_rto_target ? "text-emerald-400" : "text-red-400"}>
                    {s.rto_seconds}s {s.within_rto_target ? "(within target)" : "(over target)"}
                  </span>
                }
              />
              <Stat label="Data loss" value={s.data_loss} />
              <div>
                <div className="mb-1 text-xs text-slate-500">Procedure</div>
                <p className="text-sm text-slate-300">{s.procedure}</p>
              </div>
              <div>
                <div className="mb-1 text-xs text-slate-500">Finding</div>
                <p className="text-sm text-slate-300">{s.finding}</p>
              </div>
              <div className="text-xs text-slate-600">{s.evidence_log}</div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
