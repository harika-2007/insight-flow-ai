import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { AskResponse } from "../../lib/api/types";
import { formatDateTime, formatDuration } from "../../lib/format";
import { ResultChart } from "./ResultChart";
import { ResultsTable } from "./ResultsTable";
import { RunTrace } from "./RunTrace";
import { SqlCodeView } from "./SqlCodeView";
import { SqlError } from "./Feedback";
import { intentLabels, statusMeta } from "./status";

const PIPELINE: ReadonlyArray<readonly [string, string]> = [
  ["Classify intent", "The provider decides whether the question is answerable from business data."],
  ["Retrieve schema", "Only approved tables, columns and join paths are sent to the model."],
  ["Generate SQL", "One SELECT statement is written against that schema."],
  ["Validate", "SQLGlot inspects the statement: single SELECT, approved tables, no writes."],
  ["Execute", "The statement runs read-only with a timeout and a row limit."],
  ["Summarise", "Rows are explained in business language with a chart suggestion."],
];

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-beige-200 bg-ivory-50 px-2.5 py-1.5">
      <dt className="text-[9px] font-semibold uppercase tracking-[0.12em] text-taupe-500">{label}</dt>
      <dd className="mt-0.5 text-[11px] font-medium tabular-nums text-ink-800">{value}</dd>
    </div>
  );
}

export function AnswerPanel({
  answer,
  error,
  loading,
  elapsedMs,
}: {
  answer: AskResponse | null;
  error: ApiError | null;
  loading: boolean;
  elapsedMs: number;
}) {
  if (loading) {
    return (
      <Card>
        <CardHeader title="Agent answer" description="A run typically takes a few seconds." />
        <CardBody className="space-y-3">
          <div role="status" aria-live="polite" className="flex items-center gap-2">
            <span className="size-2 animate-pulse rounded-full bg-bronze-500" aria-hidden="true" />
            <span className="text-xs font-medium text-ink-800">
              Agent running · {(elapsedMs / 1000).toFixed(1)}s
            </span>
          </div>
          <p className="text-[11px] leading-relaxed text-taupe-500">
            Classifying the question, generating SQL, validating it against the read-only guard and
            executing it. The real per-step timings appear here when the run finishes.
          </p>
          <div className="space-y-2" aria-hidden="true">
            <div className="h-3 w-3/4 animate-pulse rounded bg-beige-200/80" />
            <div className="h-3 w-2/3 animate-pulse rounded bg-beige-200/70" />
            <div className="h-16 animate-pulse rounded-lg bg-beige-200/50" />
          </div>
        </CardBody>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <CardHeader title="Agent answer" description="The request did not complete." />
        <CardBody>
          <SqlError error={error} title="The SQL agent could not answer" />
          {error.code === "llm_not_configured" ? (
            <p className="mt-2 text-[11px] leading-relaxed text-taupe-500">
              Set <code className="font-mono">GEMINI_API_KEY</code> on the backend and restart the
              API. The platform never substitutes a canned answer.
            </p>
          ) : null}
        </CardBody>
      </Card>
    );
  }

  if (!answer) {
    return (
      <Card>
        <CardHeader
          title="How a run works"
          description="Six explicit steps — no free-roaming agent loop."
        />
        <CardBody>
          <ol className="space-y-2">
            {PIPELINE.map(([step, description], index) => (
              <li key={step} className="flex gap-2.5">
                <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border border-beige-300 bg-ivory-100 text-[10px] font-semibold text-taupe-600">
                  {index + 1}
                </span>
                <div>
                  <p className="text-[11px] font-semibold text-ink-800">{step}</p>
                  <p className="text-[11px] leading-relaxed text-taupe-500">{description}</p>
                </div>
              </li>
            ))}
          </ol>
          <p className="mt-3 border-t border-beige-200/80 pt-3 text-[11px] leading-relaxed text-taupe-500">
            Every statement is treated as untrusted. Only a validated, single SELECT reaches the
            database, and it runs on the read-only connection.
          </p>
        </CardBody>
      </Card>
    );
  }

  const meta = statusMeta[answer.status];

  return (
    <Card>
      <CardHeader
        title="Agent answer"
        description={answer.question}
        action={
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <Badge tone="neutral">{intentLabels[answer.intent]}</Badge>
            <Badge tone={meta.tone}>{meta.label}</Badge>
          </div>
        }
      />
      <CardBody className="space-y-4">
        <p className="text-sm leading-relaxed text-ink-800">{answer.explanation}</p>

        <dl className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
          <Fact
            label="Execution"
            value={
              answer.result ? formatDuration(answer.execution_duration_ms) : "not executed"
            }
          />
          <Fact label="Rows" value={answer.result ? String(answer.result.row_count) : "—"} />
          <Fact label="Validation" value={answer.validation.status.replace("_", " ")} />
          <Fact label="Run at" value={formatDateTime(answer.created_at)} />
        </dl>

        <SqlCodeView sql={answer.sql} validation={answer.validation} />

        {answer.result ? <ResultsTable result={answer.result} /> : null}
        {answer.result ? <ResultChart chart={answer.chart} result={answer.result} /> : null}

        <RunTrace trace={answer.trace} />
      </CardBody>
    </Card>
  );
}
