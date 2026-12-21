"use client";
// Incident Room: what an on-call team watches during an outage.
// Polls GET /api/live/state every second; every number comes from the running
// system (docker, Oracle, the DR Lab event log and ledger, the WhatsApp log).
import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";

type Server = { container: string; port: number; status: string; open_mode: string | null; state: string; health: string };
type Stage = { key: string; label: string; state: "done" | "active" | "pending" | "failed"; at: string | null };
type Run = {
  run_id: string; scenario: string; scenario_name: string; phase: string; finished: boolean;
  real_incident: boolean; incident_id: string | null;
  approval: { pending: boolean; plan: string | null; target_scn: number | null; asked_at: string; approved: string | null } | null;
  result: { verified: boolean; rto_seconds: number; mttd_seconds: number; rman_seconds: number; rpo_seconds: number; lost_commits: number; decision_seconds?: number | null } | null;
  stages: Stage[]; events: { t: string; msg: string }[]; rto_seconds: number | null; rto_running: boolean;
  rto_target_seconds: number; rpo_target_seconds: number; incident_at: string | null;
  until_sequence: number | null; media_recovery_seq: number | null;
  traffic: { commits: number; per_minute: number; buckets: number[]; last_commit_at: number | null };
};
type WaMsg = { at: string; status: string; kind: string; delivered: boolean; text?: string; job_type?: string };
type State = {
  now: string; servers: { primary: Server; recovery: Server }; alert_log: { container: string; lines: string[] };
  run: Run | null; busy: boolean; launching: string | null;
  whatsapp: { gateway: string; messages: WaMsg[] };
  backups: { last_job: { job_type: string; overall_status: string; recorded_at: string } | null; copy_pieces: number; copy_verified: number };
  scenarios: Record<string, { name: string; what: string; confirm: string }>;
  portal: { status: string; ms: number | null; detail: string | null; traffic: Run["traffic"] };
  watchdog: { status: string; age: number | null; checks?: number; poll_seconds?: number; healthy?: boolean; incident?: string | null };
};

const hhmmss = (iso?: string | null) => (iso ? new Date(iso).toLocaleTimeString("en-GB") : "--:--:--");
const fmtClock = (s: number | null) => {
  if (s == null) return "00:00.0";
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${(s - m * 60).toFixed(1).padStart(4, "0")}`;
};

function Dot({ color, pulse }: { color: string; pulse?: boolean }) {
  return (
    <span className="relative inline-flex h-3 w-3">
      {pulse && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-70 ${color}`} />}
      <span className={`relative inline-flex h-3 w-3 rounded-full ${color}`} />
    </span>
  );
}

function ServerTile({ title, sub, s }: { title: string; sub: string; s: Server }) {
  const look: Record<string, [string, string, string]> = {
    OPEN: ["bg-emerald-400", "border-emerald-700/60", "text-emerald-300"],
    STARTING: ["bg-amber-400", "border-amber-700/60", "text-amber-300"],
    DOWN: ["bg-red-500", "border-red-700/70", "text-red-400"],
    OFF: ["bg-slate-600", "border-slate-800", "text-slate-500"],
    STANDBY: ["bg-slate-500", "border-slate-700", "text-slate-400"],
  };
  const [dot, border, text] = look[s.status] ?? look.OFF;
  return (
    <div className={`rounded-xl border ${border} bg-slate-900/80 p-4 transition-colors duration-500`}>
      <div className="flex items-center justify-between">
        <div className="text-xs uppercase tracking-widest text-slate-400">{title}</div>
        <Dot color={dot} pulse={s.status !== "OFF" && s.status !== "STANDBY"} />
      </div>
      <div className={`mt-2 text-3xl font-bold tracking-tight ${text}`}>{s.status}</div>
      <div className="mt-1 text-xs text-slate-500">
        {sub} · port {s.port} · {s.open_mode ?? (s.state === "running" ? "instance starting" : s.status === "STANDBY" ? "started only for a disaster" : s.state)}
      </div>
    </div>
  );
}

function Banner({ st }: { st: State }) {
  const r = st.run;
  const p = st.servers.primary.status;
  let cls = "border-emerald-700/50 bg-emerald-950/40 text-emerald-300", text = "ALL SYSTEMS NORMAL", pulse = false;
  const label = r ? (r.real_incident ? `${r.incident_id} · ${r.scenario_name}` : `Scenario ${r.scenario} · ${r.scenario_name}`) : "";
  if (r && r.phase === "awaiting_approval") {
    cls = "border-amber-500 bg-amber-950/60 text-amber-200"; pulse = true;
    text = `DECISION NEEDED · ${label} · reply OK on WhatsApp or approve below`;
  } else if (r && (r.phase === "incident" || r.phase === "recovering")) {
    cls = "border-red-600 bg-red-950/60 text-red-300"; pulse = true;
    text = r.phase === "incident" ? `INCIDENT · ${label}` : `RECOVERY IN PROGRESS · ${label}`;
  } else if (r && r.phase === "preparing") {
    cls = "border-sky-700 bg-sky-950/50 text-sky-300"; text = `DRILL STARTING · Scenario ${r.scenario} · ${r.scenario_name}`;
  } else if (r && r.phase === "restored") {
    cls = "border-emerald-600 bg-emerald-950/50 text-emerald-300";
    text = r.scenario === "A" && p === "OPEN"
      ? `FAILED BACK · production OPEN again · last drill: Scenario A, RTO ${r.rto_seconds}s`
      : `SERVICE RESTORED${r.scenario === "A" ? " ON THE RECOVERY SERVER" : ""} · ${label} · RTO ${r.rto_seconds}s · data lost ${r.result?.rpo_seconds ?? "–"}s`;
    const age = r.events.length ? new Date(st.now).getTime() - new Date(r.events[r.events.length - 1].t).getTime() : 0;
    if (r.real_incident && age > 15 * 60 * 1000) { cls = "border-emerald-700/50 bg-emerald-950/40 text-emerald-300"; text = "ALL SYSTEMS NORMAL · the watchdog checks Oracle every 2 s"; }
  } else if (r && r.phase === "failed") {
    cls = "border-red-700 bg-red-950/50 text-red-300"; text = `RECOVERY FAILED · ${label}`;
  } else if (!r) {
    text = "ALL SYSTEMS NORMAL · the watchdog checks Oracle every 2 s";
  }
  const finishedRecently = r?.result && r.events.length > 0 && new Date(st.now).getTime() - new Date(r.events[r.events.length - 1].t).getTime() < 10 * 60 * 1000;
  if (p !== "OPEN" && !(r && ["incident", "recovering", "preparing"].includes(r.phase)) && st.servers.recovery.status === "OPEN" && !(finishedRecently && r?.phase === "restored")) {
    cls = "border-amber-600 bg-amber-950/40 text-amber-300"; text = "RUNNING ON THE RECOVERY SERVER · production is down, fail back when ready";
  }
  return (
    <div className={`flex items-center gap-3 rounded-xl border px-5 py-3 text-lg font-semibold tracking-wide ${cls} ${pulse ? "animate-pulse" : ""}`}>
      <Dot color={pulse ? "bg-red-500" : "bg-current"} pulse={pulse} />
      {text}
    </div>
  );
}

function Pipeline({ r }: { r: Run }) {
  const color = (s: Stage["state"]) =>
    s === "done" ? "border-emerald-500 bg-emerald-500/15 text-emerald-300" :
    s === "active" ? "border-amber-400 bg-amber-400/15 text-amber-200 animate-pulse" :
    s === "failed" ? "border-red-500 bg-red-500/10 text-red-300" : "border-slate-700 bg-slate-800/40 text-slate-500";
  return (
    <div className="flex flex-wrap items-stretch gap-2">
      {r.stages.map((s, i) => (
        <div key={s.key} className="flex items-center gap-2">
          <div className={`min-w-[104px] rounded-lg border px-2.5 py-2 transition-all duration-500 ${color(s.state)}`}>
            <div className="text-[10px] uppercase tracking-widest opacity-70">Step {i + 1}</div>
            <div className="text-sm font-semibold leading-tight">{s.label}</div>
            <div className="mt-0.5 font-mono text-[11px] opacity-80">{s.state === "done" ? hhmmss(s.at) : s.state === "active" ? "in progress…" : "—"}</div>
          </div>
          {i < r.stages.length - 1 && <span className={s.state === "done" ? "text-emerald-500" : "text-slate-700"}>➜</span>}
        </div>
      ))}
    </div>
  );
}

function Traffic({ t, incidentAt, title = "Business traffic · premium payments", unit = "commits" }: { t: Run["traffic"]; incidentAt: string | null; title?: string; unit?: string }) {
  const max = Math.max(1, ...t.buckets);
  const stopped = incidentAt !== null && (!t.last_commit_at || Date.now() / 1000 - t.last_commit_at > 8);
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <div className="text-xs uppercase tracking-widest text-slate-400">{title}</div>
        <div className={`font-mono text-sm ${stopped ? "text-red-400" : "text-emerald-300"}`}>
          {stopped ? "STOPPED" : `${t.per_minute}/min`} · {t.commits} {unit}
        </div>
      </div>
      <div className="flex h-16 items-end gap-[2px]">
        {t.buckets.map((b, i) => (
          <div key={i} className={`flex-1 rounded-t ${b ? "bg-emerald-500/80" : "bg-slate-800"}`} style={{ height: `${Math.max(4, (b / max) * 100)}%` }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[10px] text-slate-600"><span>−2 min</span><span>now</span></div>
    </div>
  );
}

function Stopwatch({ r }: { r: Run }) {
  const v = r.rto_seconds ?? 0;
  const pct = Math.min(100, (v / r.rto_target_seconds) * 100);
  const res = r.result;
  return (
    <div className="grid grid-cols-3 gap-3">
      <div className="col-span-3 rounded-xl border border-slate-800 bg-slate-950 p-4">
        <div className="text-xs uppercase tracking-widest text-slate-400">Recovery time (RTO) · from detection</div>
        <div className={`font-mono text-5xl font-bold tabular-nums ${r.rto_running ? "text-amber-300" : "text-emerald-300"}`}>{fmtClock(r.rto_seconds)}</div>
        <div className="mt-2 h-2 rounded bg-slate-800"><div className="h-2 rounded bg-gradient-to-r from-emerald-500 to-amber-400 transition-all duration-700" style={{ width: `${pct}%` }} /></div>
        <div className="mt-1 text-[11px] text-slate-500">target 15:00 · {pct.toFixed(1)}% of the budget used</div>
      </div>
      <Mini label="Detected in" value={res ? `${res.mttd_seconds}s` : "…"} tone="text-amber-300" />
      <Mini label="Data lost (RPO)" value={res ? `${res.rpo_seconds}s` : "…"} tone="text-sky-300" sub="target 5:00" />
      {r.real_incident && r.scenario === "mass_delete"
        ? <Mini label="Human decision" value={res?.decision_seconds != null ? `${res.decision_seconds}s` : r.approval?.pending ? "waiting" : "…"} tone="text-violet-300" sub={`${res ? res.lost_commits : "…"} transactions to re-enter`} />
        : <Mini label={r.real_incident ? "Transactions to re-enter" : "Commits to re-enter"} value={res ? `${res.lost_commits}` : "…"} tone="text-violet-300" sub="from the ledger" />}
    </div>
  );
}

function Mini({ label, value, tone, sub }: { label: string; value: string; tone: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
      <div className="text-[10px] uppercase tracking-widest text-slate-500">{label}</div>
      <div className={`font-mono text-2xl font-bold ${tone}`}>{value}</div>
      {sub && <div className="text-[10px] text-slate-600">{sub}</div>}
    </div>
  );
}

function Phone({ wa }: { wa: State["whatsapp"] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.scrollTo({ top: 1e6, behavior: "smooth" }); }, [wa.messages.length]);
  const icon = (s: string) => ({ INCIDENT: "🔴", RECOVERING: "🟠", RECOVERED: "🟢", RECOVERY_FAILED: "❌", FAILED: "⚠️", PARTIAL: "🟡", SUCCESS: "✅" } as Record<string, string>)[s] ?? "•";
  return (
    <div className="mx-auto w-full max-w-[300px] rounded-[2.2rem] border-[6px] border-slate-700 bg-slate-800 p-1 shadow-2xl">
      <div className="rounded-[1.7rem] bg-[#0b141a] pb-3">
        <div className="flex items-center gap-2 rounded-t-[1.7rem] bg-[#1f2c33] px-4 py-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-600 text-xs font-bold">AA</div>
          <div>
            <div className="text-sm font-semibold text-slate-100">Atlas On-call</div>
            <div className="text-[10px] text-slate-400">manager&apos;s phone · gateway {wa.gateway}</div>
          </div>
        </div>
        <div ref={ref} className="h-[430px] space-y-2 overflow-y-auto px-3 pt-3">
          {wa.messages.length === 0 && <div className="mt-20 text-center text-xs text-slate-500">No message yet.</div>}
          {wa.messages.map((m, i) => (
            <div key={i} className="max-w-[92%] rounded-lg rounded-tl-none bg-[#202c33] px-3 py-2 text-[12px] text-slate-100 shadow">
              <div className="whitespace-pre-line leading-snug">
                {m.text ? m.text.replace(/\*/g, "") : `${icon(m.status)} ${m.status} · ${m.job_type ?? ""}${m.kind === "image" ? "\n📎 report card" : ""}`}
              </div>
              {m.kind === "image" && m.text && <div className="mt-1 rounded bg-emerald-900/50 px-2 py-1 text-[11px] text-emerald-200">📎 incident_report.png</div>}
              <div className="mt-1 text-right text-[10px] text-slate-400">{hhmmss(m.at)} {m.delivered ? "✓✓" : "✗"}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function Confirm({ title, what, phrase, onCancel, onOk, busy }: { title: string; what: string; phrase: string; onCancel: () => void; onOk: () => void; busy: boolean }) {
  const [v, setV] = useState("");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70">
      <div className="w-[440px] rounded-xl border border-red-800 bg-slate-900 p-6">
        <div className="text-xs uppercase tracking-widest text-red-400">Destructive operation · human approval</div>
        <h3 className="mt-1 text-xl font-semibold text-slate-100">{title}</h3>
        <p className="mt-2 text-sm text-slate-400">{what}</p>
        <p className="mt-4 text-sm text-slate-300">Type <span className="font-mono font-bold text-red-300">{phrase}</span> to confirm:</p>
        <input autoFocus value={v} onChange={(e) => setV(e.target.value)} className="mt-2 w-full rounded border border-slate-700 bg-slate-800 px-3 py-2 font-mono text-slate-100" />
        <div className="mt-4 flex justify-end gap-2">
          <button onClick={onCancel} className="rounded px-4 py-2 text-sm text-slate-400 hover:text-slate-200">Cancel</button>
          <button disabled={v.trim().toUpperCase() !== phrase || busy} onClick={onOk}
            className="rounded bg-red-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-30">Approve</button>
        </div>
      </div>
    </div>
  );
}

function AlertLog({ container, lines }: { container: string; lines: string[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.scrollTo({ top: 1e6 }); }, [lines]);
  return (
    <div className="rounded-xl border border-slate-800 bg-black/60 p-4">
      <div className="mb-2 text-xs uppercase tracking-widest text-slate-400">Oracle alert log · {container} · live</div>
      <div ref={ref} className="h-[190px] overflow-y-auto font-mono text-[11px] leading-relaxed text-emerald-200/90">
        {lines.length === 0 ? <span className="text-slate-600">server not running</span> :
          lines.map((l, i) => <div key={i} className={/info:/.test(l) ? "text-slate-400" : /ORA-|Shutting|shutdown/.test(l) ? "text-red-300" : /Media Recovery|restore/i.test(l) ? "text-amber-200" : ""}>{l}</div>)}
      </div>
    </div>
  );
}

export default function IncidentRoom() {
  const [st, setSt] = useState<State | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ask, setAsk] = useState<null | { id: string; title: string; what: string; phrase: string; path: string }>(null);
  const [sending, setSending] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [drills, setDrills] = useState(false);
  useEffect(() => { setDrills(new URLSearchParams(window.location.search).has("drills")); }, []);

  const poll = useCallback(() => {
    apiFetch<State>("/api/live/state").then((s) => { setSt(s); setErr(null); }).catch((e) => setErr(e.message));
  }, []);
  useEffect(() => { poll(); const t = setInterval(poll, 1000); return () => clearInterval(t); }, [poll]);

  async function approve() {
    if (!ask) return;
    setSending(true);
    try {
      await apiFetch(ask.path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm: ask.phrase }) });
      setNote(ask.id === "failback" ? "Production is starting (about 1 minute)." : ask.id === "approve" ? "Recovery approved. The watchdog is restoring the database: watch the pipeline and the phone." : `Scenario ${ask.id} launched. Watch the pipeline and the phone.`);
    } catch (e) {
      setNote(e instanceof ApiError ? `Refused: ${e.message}` : "Refused");
    } finally { setSending(false); setAsk(null); poll(); }
  }

  if (!st) return <p className="text-slate-400">{err ?? "Connecting to the Incident Room…"}</p>;
  const r = st.run;
  const primaryDown = st.servers.primary.status === "DOWN" || st.servers.primary.status === "OFF";

  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Atlas Assurance · Operations Center</h1>
          <p className="text-sm text-slate-500">DBA team only · live view of the customer portal, Oracle, the watchdog and the on-call channel · refreshed every second</p>
        </div>
        <div className="text-right font-mono text-2xl text-slate-300">{hhmmss(st.now)}</div>
      </div>

      <Banner st={st} />
      {note && <div className="rounded border border-slate-700 bg-slate-900 px-4 py-2 text-sm text-slate-300">{note}</div>}
      {r?.approval?.pending && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border-2 border-amber-500 bg-amber-950/40 p-5">
          <div className="max-w-4xl">
            <div className="text-xs uppercase tracking-widest text-amber-400">Human decision required · {r.incident_id}</div>
            <div className="mt-1 text-lg font-semibold text-amber-100">{r.events.find((e) => e.msg.startsWith("INCIDENT"))?.msg.replace("INCIDENT: ", "")}</div>
            <div className="mt-2 text-sm text-amber-200/80">{r.approval.plan}</div>
            <div className="mt-2 text-xs text-amber-300/70">The on-call manager can also approve by replying OK to the WhatsApp alert. Waiting since {hhmmss(r.approval.asked_at)}.</div>
          </div>
          <button onClick={() => setAsk({ id: "approve", title: `Approve recovery · ${r.incident_id}`, what: r.approval?.plan ?? "", phrase: "APPROVE", path: `/api/live/incidents/${r.run_id}/approve` })}
            className="rounded-lg bg-amber-500 px-6 py-3 text-base font-bold text-slate-950 hover:bg-amber-400">Approve recovery</button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <div className={`rounded-xl border bg-slate-900/80 p-4 transition-colors duration-500 ${st.portal.status === "UP" ? "border-emerald-700/60" : "border-red-700/70"}`}>
          <div className="flex items-center justify-between">
            <div className="text-xs uppercase tracking-widest text-slate-400">Customer portal</div>
            <Dot color={st.portal.status === "UP" ? "bg-emerald-400" : "bg-red-500"} pulse />
          </div>
          <div className={`mt-2 text-3xl font-bold tracking-tight ${st.portal.status === "UP" ? "text-emerald-300" : "text-red-400"}`}>{st.portal.status}</div>
          <div className="mt-1 truncate text-xs text-slate-500" title={st.portal.detail ?? ""}>
            {st.portal.status === "UP" ? `atlas :8080 · ${st.portal.ms} ms · ${st.portal.traffic.per_minute} tx/min` : st.portal.detail ?? "customers see the maintenance banner"}
          </div>
        </div>
        <ServerTile title="Production database" sub="Oracle 23ai · ARCHIVELOG" s={st.servers.primary} />
        <div className={`rounded-xl border bg-slate-900/80 p-4 ${st.watchdog.status === "watching" ? "border-sky-700/60" : st.watchdog.status === "incident" ? "border-amber-600" : "border-slate-800"}`}>
          <div className="flex items-center justify-between">
            <div className="text-xs uppercase tracking-widest text-slate-400">Watchdog</div>
            <Dot color={st.watchdog.status === "watching" ? "bg-sky-400" : st.watchdog.status === "incident" ? "bg-amber-400" : "bg-slate-600"} pulse={st.watchdog.status !== "OFF"} />
          </div>
          <div className={`mt-2 text-3xl font-bold tracking-tight ${st.watchdog.status === "watching" ? "text-sky-300" : st.watchdog.status === "incident" ? "text-amber-300" : "text-slate-500"}`}>
            {st.watchdog.status === "watching" ? "WATCHING" : st.watchdog.status === "incident" ? "HANDLING" : "OFF"}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {st.watchdog.status === "OFF" ? "not running: scripts/platform.sh start" : `check every ${st.watchdog.poll_seconds ?? 2} s · last ${st.watchdog.age}s ago · ${st.watchdog.checks ?? 0} checks`}
          </div>
        </div>
        <div className="rounded-xl border border-violet-800/50 bg-slate-900/80 p-4">
          <div className="text-xs uppercase tracking-widest text-slate-400">Separate copy</div>
          <div className="mt-2 text-3xl font-bold text-violet-300">{st.backups.copy_verified}<span className="text-lg text-slate-500"> / {st.backups.copy_pieces}</span></div>
          <div className="mt-1 text-xs text-slate-500">pieces SHA-256 verified · read-only</div>
        </div>
        <div className="rounded-xl border border-sky-800/50 bg-slate-900/80 p-4">
          <div className="text-xs uppercase tracking-widest text-slate-400">Last scheduled backup</div>
          <div className={`mt-2 text-2xl font-bold ${st.backups.last_job?.overall_status === "SUCCESS" ? "text-sky-300" : "text-amber-300"}`}>
            {st.backups.last_job?.overall_status ?? "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500">{st.backups.last_job ? `${st.backups.last_job.job_type} · ${hhmmss(st.backups.last_job.recorded_at)}` : "no job yet"} · every 4 min</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="text-xs uppercase tracking-widest text-slate-400">{r?.real_incident ? "Incident pipeline" : "Recovery pipeline"} {r ? `· ${r.run_id}` : ""}</div>
              {r?.scenario === "A" && !r.finished && r.until_sequence && (
                <div className="font-mono text-xs text-amber-300">archived log applied: seq {r.media_recovery_seq ?? "…"} / until {r.until_sequence ?? "…"}</div>
              )}
            </div>
            {r ? <Pipeline r={r} /> : <p className="text-sm text-slate-500">No incident so far. The watchdog checks Oracle every 2 seconds.</p>}
          </div>
          {!r && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <Traffic t={st.portal.traffic} incidentAt={null} title="Customer traffic · confirmed by the portal" unit="transactions" />
            </div>
          )}
          {r && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4"><Stopwatch r={r} /></div>
              <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4">
                {r.real_incident
                  ? <Traffic t={st.portal.traffic} incidentAt={r.finished ? null : r.incident_at} title="Customer traffic · confirmed by the portal" unit="transactions" />
                  : <Traffic t={r.traffic} incidentAt={r.incident_at} />}
                <div className="h-[150px] overflow-y-auto font-mono text-[11px] leading-relaxed">
                  {r.events.slice().reverse().map((e, i) => (
                    <div key={i} className={e.msg.startsWith("INCIDENT") ? "text-red-400" : /^(DETECTED|WAITING|APPROVED)/.test(e.msg) ? "text-amber-300" : /OPEN|ONLINE|verification/.test(e.msg) ? "text-emerald-300" : "text-slate-400"}>
                      <span className="text-slate-600">{hhmmss(e.t)}</span> {e.msg.length > 150 ? e.msg.slice(0, 150) + "…" : e.msg}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
          <AlertLog container={st.alert_log.container} lines={st.alert_log.lines} />
        </div>
        <div className="space-y-3">
          <Phone wa={st.whatsapp} />
        </div>
      </div>

      {drills && <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="mb-3 text-xs uppercase tracking-widest text-slate-400">DR Lab drills (test environment) · each one needs a typed approval</div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          {Object.entries(st.scenarios).map(([id, s]) => (
            <button key={id} disabled={st.busy || primaryDown}
              onClick={() => setAsk({ id, title: `Scenario ${id} · ${s.name}`, what: s.what, phrase: s.confirm, path: `/api/live/scenarios/${id}/run` })}
              className="rounded-lg border border-slate-700 bg-slate-800/60 p-3 text-left transition hover:border-red-500 hover:bg-red-950/30 disabled:opacity-30">
              <div className="text-sm font-semibold text-slate-100">Scenario {id} · {s.name}</div>
              <div className="mt-1 text-xs text-slate-400">{s.what}</div>
            </button>
          ))}
          <button disabled={st.busy || !primaryDown}
            onClick={() => setAsk({ id: "failback", title: "Fail back to production", what: "Start the production server again after a site disaster drill.", phrase: "FAIL BACK", path: "/api/live/primary/start" })}
            className="rounded-lg border border-emerald-800 bg-emerald-950/30 p-3 text-left transition hover:border-emerald-500 disabled:opacity-30">
            <div className="text-sm font-semibold text-emerald-200">Fail back</div>
            <div className="mt-1 text-xs text-slate-400">Restart production after Scenario A.</div>
          </button>
        </div>
      </div>}

      {ask && <Confirm title={ask.title} what={ask.what} phrase={ask.phrase} busy={sending} onCancel={() => setAsk(null)} onOk={approve} />}
    </div>
  );
}
