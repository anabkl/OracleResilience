// Shared instrument-panel primitives. One structural rule carried through
// the whole app: a panel showing a value read from the running system
// gets <LiveDot/>; a panel showing a past, already-evidenced result gets
// <RecordedStamp/>. Nothing else distinguishes "live" from "historical" —
// keep it to that one device rather than decorating each differently.

export function Panel({
  title,
  live,
  recordedAt,
  action,
  children,
}: {
  title: string;
  live?: boolean;
  recordedAt?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded border border-border bg-surface p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-medium text-text">{title}</h2>
          {live && <LiveDot />}
          {recordedAt && <RecordedStamp at={recordedAt} />}
        </div>
        {action}
      </div>
      {children}
    </div>
  );
}

export function LiveDot() {
  return (
    <span className="flex items-center gap-1.5 text-[11px] text-ok">
      <span className="live-dot h-1.5 w-1.5 rounded-full bg-ok" />
      live
    </span>
  );
}

export function RecordedStamp({ at }: { at: string }) {
  return (
    <span className="rounded border border-border-strong px-1.5 py-0.5 font-mono text-[11px] text-muted">
      recorded {at}
    </span>
  );
}

export function Stat({ label, value, mono = true }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div>
      <div className="text-xs text-muted">{label}</div>
      <div className={`mt-0.5 text-lg font-semibold text-text ${mono ? "font-mono tabular" : ""}`}>{value}</div>
    </div>
  );
}

const STATUS_STYLES: Record<string, string> = {
  ok: "bg-ok-dim/30 text-ok border-ok-dim",
  warn: "bg-warn-dim/30 text-warn border-warn-dim",
  crit: "bg-crit-dim/30 text-crit-text border-crit-dim",
  neutral: "bg-surface-raised text-muted border-border-strong",
};

function classifyStatus(status: string): keyof typeof STATUS_STYLES {
  const s = status.toUpperCase();
  if (["SUCCESS", "READ WRITE", "OPEN", "STARTED", "PRIMARY"].includes(s)) return "ok";
  if (["FAILED", "CLOSED", "ERROR"].includes(s)) return "crit";
  if (["WARNING", "DEGRADED", "RESTRICTED"].includes(s)) return "warn";
  return "neutral";
}

export function StatusPill({ status }: { status: string }) {
  const kind = classifyStatus(status);
  return (
    <span
      className={`inline-block rounded border px-2 py-0.5 font-mono text-xs ${STATUS_STYLES[kind]}`}
    >
      {status}
    </span>
  );
}

export function ProgressBar({ pct, tone = "ok" }: { pct: number; tone?: "ok" | "warn" | "crit" }) {
  const color = tone === "crit" ? "bg-crit" : tone === "warn" ? "bg-warn" : "bg-ok";
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-raised">
      <div className={`h-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded border border-dashed border-border-strong p-6 text-center text-sm text-muted">
      {message}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded border border-crit-dim bg-crit-dim/10 p-6 text-center">
      <p className="text-sm text-crit-text">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="rounded border border-border-strong px-3 py-1 text-xs text-text hover:border-accent hover:text-accent-text-text"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function LoadingPanel() {
  return (
    <div className="animate-pulse rounded border border-border bg-surface p-5">
      <div className="mb-4 h-4 w-32 rounded bg-surface-raised" />
      <div className="space-y-2">
        <div className="h-3 w-full rounded bg-surface-raised" />
        <div className="h-3 w-2/3 rounded bg-surface-raised" />
      </div>
    </div>
  );
}
