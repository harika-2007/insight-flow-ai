import type { AgentStep } from "../../lib/api/types";
import { cn } from "../../lib/cn";
import { formatDuration } from "../../lib/format";
import { nodeLabels } from "./status";

export function RunTrace({ trace }: { trace: AgentStep[] }) {
  if (trace.length === 0) return null;

  return (
    <section className="space-y-2">
      <h3 className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
        Processing trace
      </h3>
      <ol className="grid gap-1.5 sm:grid-cols-2">
        {trace.map((step, index) => (
          <li
            key={`${step.node}-${index}`}
            className="flex items-center gap-2 rounded-lg border border-beige-200 bg-ivory-50 px-2.5 py-1.5"
          >
            <span
              className={cn(
                "size-1.5 shrink-0 rounded-full",
                step.status === "failed" ? "bg-terracotta-500" : "bg-sage-500",
              )}
              aria-hidden="true"
            />
            <span className="flex-1 text-[11px] text-ink-700">
              {nodeLabels[step.node] ?? step.node}
            </span>
            {step.detail ? (
              <span className="max-w-[9rem] truncate text-[10px] text-taupe-500" title={step.detail}>
                {step.detail}
              </span>
            ) : null}
            <span className="tabular-nums text-[10px] text-taupe-500">
              {formatDuration(step.duration_ms)}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
