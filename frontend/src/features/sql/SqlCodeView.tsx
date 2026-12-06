import { Badge } from "../../components/ui/Badge";
import type { SQLValidation } from "../../lib/api/types";

const labels: Record<SQLValidation["status"], string> = {
  valid: "Valid SELECT",
  rejected: "Rejected by guard",
  not_run: "Not validated",
};

export function SqlCodeView({ sql, validation }: { sql: string | null; validation: SQLValidation }) {
  if (!sql) return null;

  const valid = validation.status === "valid";

  return (
    <div className="overflow-hidden rounded-lg border border-beige-300 bg-ivory-100/70">
      <div className="flex items-center justify-between gap-2 border-b border-beige-200 px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-taupe-500">
          generated sql
        </span>
        <Badge tone={valid ? "sage" : "terracotta"}>{labels[validation.status]}</Badge>
      </div>
      <pre className="overflow-x-auto px-3 py-2.5 text-[11.5px] leading-relaxed">
        <code className="font-mono text-ink-800">{sql}</code>
      </pre>
      {validation.status === "valid" ? (
        <p className="border-t border-beige-200 px-3 py-1.5 text-[10px] text-taupe-500">
          {validation.statement_type ?? "SELECT"}
          {validation.tables.length ? ` · tables: ${validation.tables.join(", ")}` : null}
        </p>
      ) : null}
      {validation.issues.length ? (
        <ul className="space-y-1 border-t border-beige-200 bg-terracotta-100/40 px-3 py-2">
          {validation.issues.map((issue) => (
            <li key={issue.code} className="text-[11px] leading-relaxed text-terracotta-500">
              <span className="font-mono text-[10px] uppercase tracking-wide">{issue.code}</span>{" "}
              — {issue.message}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
