export function Card({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900 p-5">
      <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-slate-400">
        {title}
      </h2>
      {children}
    </div>
  );
}

export function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-lg font-semibold text-slate-100">{value}</div>
    </div>
  );
}

export function Badge({ status }: { status: string }) {
  const color =
    status === "SUCCESS" || status === "success" || status === "READ WRITE"
      ? "bg-emerald-900 text-emerald-300"
      : status === "FAILED" || status === "failed"
        ? "bg-red-900 text-red-300"
        : "bg-slate-800 text-slate-300";
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${color}`}>{status}</span>;
}
