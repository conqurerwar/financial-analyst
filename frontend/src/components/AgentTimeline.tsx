import { CheckCircle2, Circle, Loader2 } from "lucide-react";

export interface StepProgress {
  node: string;
  label: string;
  status: "pending" | "running" | "done";
}

interface Props {
  steps: StepProgress[];
  resolvedTitle?: string;
}

export function AgentTimeline({ steps, resolvedTitle }: Props) {
  return (
    <div className="no-print bg-slate-900/70 border border-slate-800 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Autonomous Agent Pipeline
        </h3>
        {resolvedTitle && (
          <span className="text-xs font-mono px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-700/50 text-emerald-300">
            {resolvedTitle}
          </span>
        )}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        {steps.map((s) => (
          <div
            key={s.node}
            className={`flex items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition ${
              s.status === "done"
                ? "bg-emerald-950/30 border-emerald-700/50 text-emerald-200"
                : s.status === "running"
                ? "bg-sky-950/40 border-sky-500/60 text-sky-100"
                : "bg-slate-950/50 border-slate-800 text-slate-500"
            }`}
          >
            {s.status === "done" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : s.status === "running" ? (
              <Loader2 className="w-4 h-4 text-sky-400 animate-spin shrink-0" />
            ) : (
              <Circle className="w-4 h-4 text-slate-600 shrink-0" />
            )}
            <span className="truncate font-medium">{s.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
