import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { KnowledgeAnswer, SourceReference } from "../../lib/api/types";
import { formatDateTime, formatDuration } from "../../lib/format";
import { KnowledgeError } from "./Feedback";
import { answerStatusMeta, pipelineLabels } from "./status";

const PIPELINE: ReadonlyArray<readonly [string, string]> = [
  ["Validate", "The file type, size and bytes are checked before any parser runs."],
  ["Extract", "Text is read per page, cleaned and normalised."],
  ["Chunk", "Overlapping chunks are cut and never span a page boundary."],
  ["Embed", "Each chunk becomes a vector with the configured embedding provider."],
  ["Retrieve", "Your question is embedded and the closest chunks are fetched."],
  ["Answer", "The model answers from those excerpts, and citations are rebuilt from them."],
];

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-beige-200 bg-ivory-50 px-2.5 py-1.5">
      <dt className="text-[9px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
        {label}
      </dt>
      <dd className="mt-0.5 text-[11px] font-medium tabular-nums text-ink-800">{value}</dd>
    </div>
  );
}

function Citation({ citation }: { citation: SourceReference }) {
  return (
    <li className="rounded-lg border border-beige-200 bg-ivory-50 px-3 py-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="grid size-5 shrink-0 place-items-center rounded-full border border-bronze-300 bg-bronze-100 text-[10px] font-semibold text-bronze-600">
          {citation.number}
        </span>
        <p className="text-[11px] font-semibold text-ink-800">{citation.document_name}</p>
        {citation.page_number === null ? null : (
          <Badge tone="neutral">page {citation.page_number}</Badge>
        )}
        <span className="ml-auto font-mono text-[10px] text-taupe-500">
          similarity {citation.score.toFixed(2)}
        </span>
      </div>
      <p className="mt-1.5 border-l-2 border-beige-300 pl-2 text-[11px] leading-relaxed text-taupe-600">
        {citation.excerpt}
      </p>
    </li>
  );
}

export function AnswerCard({
  answer,
  error,
  loading,
  elapsedMs,
}: {
  answer: KnowledgeAnswer | null;
  error: ApiError | null;
  loading: boolean;
  elapsedMs: number;
}) {
  if (loading) {
    return (
      <Card>
        <CardHeader
          title="Answer"
          description="Retrieval and generation usually take a few seconds."
        />
        <CardBody className="space-y-3">
          <div role="status" aria-live="polite" className="flex items-center gap-2">
            <span className="size-2 animate-pulse rounded-full bg-bronze-500" aria-hidden="true" />
            <span className="text-xs font-medium text-ink-800">
              Searching the documents · {(elapsedMs / 1000).toFixed(1)}s
            </span>
          </div>
          <p className="text-[11px] leading-relaxed text-taupe-500">
            Embedding the question, fetching the closest chunks and asking the provider to answer
            from them only.
          </p>
          <div className="space-y-2" aria-hidden="true">
            <div className="h-3 w-4/5 animate-pulse rounded bg-beige-200/80" />
            <div className="h-3 w-2/3 animate-pulse rounded bg-beige-200/70" />
            <div className="h-14 animate-pulse rounded-lg bg-beige-200/50" />
          </div>
        </CardBody>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <CardHeader title="Answer" description="The request did not complete." />
        <CardBody>
          <KnowledgeError error={error} title="The knowledge base could not answer" />
          {error.code === "llm_not_configured" ? (
            <p className="mt-2 text-[11px] leading-relaxed text-taupe-500">
              Upload and indexing work without a key; answering needs one. Set{" "}
              <code className="font-mono">GEMINI_API_KEY</code> on the backend and restart the API.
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
          title="How an answer is built"
          description="Six explicit stages — retrieval first, generation second."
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
            When retrieval finds nothing, the model is not called at all. Citation names, pages and
            quotes always come from stored chunks, never from the model's reply.
          </p>
        </CardBody>
      </Card>
    );
  }

  const meta = answerStatusMeta[answer.status];

  return (
    <Card>
      <CardHeader
        title="Answer"
        description={answer.question}
        action={
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <Badge tone={meta.tone}>{meta.label}</Badge>
            <Badge tone="neutral">{answer.citations.length} citation(s)</Badge>
          </div>
        }
      />
      <CardBody className="space-y-4">
        <p className="whitespace-pre-line text-sm leading-relaxed text-ink-800">{answer.answer}</p>

        {answer.status === "insufficient_sources" ? (
          <p className="rounded-lg border border-bronze-200 bg-bronze-100/60 px-3 py-2 text-[11px] leading-relaxed text-taupe-600">
            The retrieved excerpts did not support an answer, so none was asserted and no citation
            was shown.
          </p>
        ) : null}

        {answer.status === "no_sources" ? (
          <p className="rounded-lg border border-beige-300 bg-ivory-100 px-3 py-2 text-[11px] leading-relaxed text-taupe-600">
            No chunk scored above the similarity threshold of the configured embedding backend, so
            nothing was sent to the model.
          </p>
        ) : null}

        <dl className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
          <Fact label="Retrieval" value={formatDuration(answer.retrieval_duration_ms)} />
          <Fact label="Generation" value={formatDuration(answer.generation_duration_ms)} />
          <Fact
            label="Top score"
            value={answer.top_score === null ? "—" : answer.top_score.toFixed(2)}
          />
          <Fact label="Run at" value={formatDateTime(answer.created_at)} />
        </dl>

        {answer.citations.length > 0 ? (
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
              Sources
            </p>
            <ul className="mt-2 space-y-2">
              {answer.citations.map((citation) => (
                <Citation key={`${citation.document_id}-${citation.chunk_index}`} citation={citation} />
              ))}
            </ul>
          </div>
        ) : null}

        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
            Processing trace
          </p>
          <ul className="mt-2 space-y-1.5">
            {answer.trace.map((step) => (
              <li
                key={step.node}
                className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg border border-beige-200 bg-ivory-50 px-2.5 py-1.5"
              >
                <span className="text-[11px] font-medium text-ink-800">
                  {pipelineLabels[step.node] ?? step.node}
                </span>
                <span className="text-[10px] tabular-nums text-taupe-500">
                  {step.detail ? `${step.detail} · ` : ""}
                  {formatDuration(step.duration_ms)}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 font-mono text-[10px] text-taupe-500">
            {answer.embedding_provider} · {answer.embedding_model} · {answer.vector_backend}
            {answer.model ? ` · ${answer.model}` : ""}
          </p>
        </div>
      </CardBody>
    </Card>
  );
}
