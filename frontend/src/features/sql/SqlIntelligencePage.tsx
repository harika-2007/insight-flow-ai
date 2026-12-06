import { useCallback, useState } from "react";

import { Badge } from "../../components/ui/Badge";
import { Card, CardBody } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import type { PlatformStatus } from "../../hooks/useReadiness";
import { useApiResource } from "../../hooks/useApiResource";
import { ApiError } from "../../lib/api/client";
import { sqlApi } from "../../lib/api/endpoints";
import type { AskResponse } from "../../lib/api/types";
import { AnswerPanel } from "./AnswerPanel";
import { GuardrailsPanel } from "./GuardrailsPanel";
import { HistoryPanel } from "./HistoryPanel";
import { QuestionPanel } from "./QuestionPanel";

const EXAMPLES = [
  "Which cities generate the most revenue?",
  "What are the five best-selling products by revenue?",
  "How many support tickets are open by priority?",
  "Show monthly revenue for the last six months",
];

export function SqlIntelligencePage({ status }: { status: PlatformStatus }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);

  const history = useApiResource(sqlApi.history);
  const schema = useApiResource(sqlApi.schema);

  const configured = status.readiness ? status.readiness.llm_configured : null;
  const disabled = configured === false;
  const refreshHistory = history.refresh;

  const submit = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (trimmed.length < 3 || submitting) return;

      setSubmitting(true);
      setError(null);
      setAnswer(null);
      setElapsedMs(0);
      const startedAt = performance.now();
      const timer = window.setInterval(() => {
        setElapsedMs(performance.now() - startedAt);
      }, 100);

      try {
        const response = await sqlApi.ask(trimmed);
        setAnswer(response);
        setElapsedMs(performance.now() - startedAt);
        refreshHistory();
      } catch (cause) {
        setError(
          cause instanceof ApiError
            ? cause
            : new ApiError({
                message: "Unexpected client error while calling the SQL agent.",
                status: 0,
                code: "unknown",
              }),
        );
      } finally {
        window.clearInterval(timer);
        setSubmitting(false);
      }
    },
    [submitting, refreshHistory],
  );

  return (
    <div className="space-y-6">
      <header>
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bronze-600">
            SQL Intelligence
          </p>
          <Badge tone={configured ? "sage" : configured === false ? "bronze" : "neutral"}>
            {configured === null
              ? "Provider status unknown"
              : configured
                ? "LLM provider configured"
                : "LLM provider not configured"}
          </Badge>
        </div>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink-900">
          Ask your business data a question.
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-taupe-600">
          Questions become SQL through the configured provider, are checked by a read-only guard
          and run on a restricted PostgreSQL connection. Every answer shows the statement that
          actually executed.
        </p>
      </header>

      {disabled ? (
        <Card className="border-bronze-200 bg-bronze-100/50">
          <CardBody className="flex items-start gap-2.5">
            <Icon name="shield" className="mt-0.5 size-4 shrink-0 text-bronze-600" />
            <div>
              <p className="text-xs font-semibold text-ink-900">No LLM provider is configured</p>
              <p className="mt-1 text-[11px] leading-relaxed text-taupe-600">
                Set <code className="font-mono">GEMINI_API_KEY</code> on the backend and restart the
                API to enable the agent. Until then the endpoint answers{" "}
                <code className="font-mono">503 llm_not_configured</code> — no sample answers are
                shown. Schema, guardrails and history are live.
              </p>
            </div>
          </CardBody>
        </Card>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-5">
          <QuestionPanel
            value={question}
            onChange={setQuestion}
            onSubmit={submit}
            submitting={submitting}
            disabled={disabled}
            examples={EXAMPLES}
          />
          <AnswerPanel answer={answer} error={error} loading={submitting} elapsedMs={elapsedMs} />
        </div>

        <div className="space-y-5">
          <HistoryPanel
            data={history.data}
            error={history.error}
            loading={history.loading}
            onRefresh={history.refresh}
          />
          <GuardrailsPanel data={schema.data} error={schema.error} loading={schema.loading} />
        </div>
      </div>
    </div>
  );
}
