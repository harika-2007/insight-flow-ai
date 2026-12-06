import { useCallback, useState } from "react";

import { Badge } from "../../components/ui/Badge";
import { Card, CardBody } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import type { PlatformStatus } from "../../hooks/useReadiness";
import { useApiResource } from "../../hooks/useApiResource";
import { ApiError } from "../../lib/api/client";
import { knowledgeApi } from "../../lib/api/endpoints";
import type { KnowledgeAnswer, KnowledgeDocument } from "../../lib/api/types";
import { KnowledgeError } from "./Feedback";
import { AnswerCard } from "./AnswerCard";
import { AskPanel } from "./AskPanel";
import { ConfigPanel } from "./ConfigPanel";
import { DocumentList } from "./DocumentList";
import { HistoryPanel } from "./HistoryPanel";
import { UploadPanel } from "./UploadPanel";

const EXAMPLES = [
  "What does the refund policy say about manager approval?",
  "How long does express shipping take?",
  "What is the warranty period for hardware?",
  "Who answers tier two support tickets?",
];

const FALLBACK_MAX_UPLOAD = 10 * 1024 * 1024;

function asApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause;
  return new ApiError({
    message: "Unexpected client error while calling the knowledge API.",
    status: 0,
    code: "unknown",
  });
}

export function KnowledgePage({ status }: { status: PlatformStatus }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<KnowledgeAnswer | null>(null);
  const [askError, setAskError] = useState<ApiError | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<ApiError | null>(null);
  const [uploaded, setUploaded] = useState<KnowledgeDocument | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<ApiError | null>(null);

  const config = useApiResource(knowledgeApi.config);
  const documents = useApiResource(knowledgeApi.documents);
  const history = useApiResource(knowledgeApi.history);

  const refreshLibrary = useCallback(() => {
    documents.refresh();
    history.refresh();
    config.refresh();
  }, [documents, history, config]);

  const upload = useCallback(
    async (file: File) => {
      setUploading(true);
      setUploadError(null);
      setUploaded(null);
      setDeleteError(null);
      try {
        const document = await knowledgeApi.upload(file);
        setUploaded(document);
        refreshLibrary();
      } catch (cause) {
        setUploadError(asApiError(cause));
      } finally {
        setUploading(false);
      }
    },
    [refreshLibrary],
  );

  const remove = useCallback(
    async (documentId: number) => {
      setDeletingId(documentId);
      setDeleteError(null);
      try {
        await knowledgeApi.remove(documentId);
        // An answer that cited the deleted document is no longer backed by it.
        if (answer?.citations.some((citation) => citation.document_id === documentId)) {
          setAnswer(null);
        }
        setUploaded((current) => (current?.id === documentId ? null : current));
        refreshLibrary();
      } catch (cause) {
        setDeleteError(asApiError(cause));
      } finally {
        setDeletingId(null);
      }
    },
    [answer, refreshLibrary],
  );

  const submit = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (trimmed.length < 3 || submitting) return;

      setSubmitting(true);
      setAskError(null);
      setAnswer(null);
      setElapsedMs(0);
      const startedAt = performance.now();
      const timer = window.setInterval(() => {
        setElapsedMs(performance.now() - startedAt);
      }, 100);

      try {
        setAnswer(await knowledgeApi.ask(trimmed));
        setElapsedMs(performance.now() - startedAt);
        history.refresh();
      } catch (cause) {
        setAskError(asApiError(cause));
      } finally {
        window.clearInterval(timer);
        setSubmitting(false);
      }
    },
    [submitting, history],
  );

  const noProvider = config.data ? !config.data.llm_configured : null;
  const readyCount = documents.data?.ready_count ?? 0;
  const askDisabled = noProvider === true || readyCount === 0;
  const disabledReason =
    noProvider === true
      ? "Answering needs GEMINI_API_KEY on the backend; upload and indexing already work."
      : readyCount === 0
        ? "Upload and index a document first — there is nothing to retrieve yet."
        : "";

  return (
    <div className="space-y-6">
      <header>
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bronze-600">
            Knowledge Intelligence
          </p>
          <Badge tone={noProvider ? "bronze" : noProvider === false ? "sage" : "neutral"}>
            {noProvider === null
              ? "Provider status unknown"
              : noProvider
                ? "LLM provider not configured"
                : "LLM provider configured"}
          </Badge>
          {config.data ? (
            <Badge tone="neutral">
              {config.data.embedding.provider} · {config.data.vector_store.backend}
            </Badge>
          ) : null}
        </div>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink-900">
          Ask your documents, not the internet.
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-taupe-600">
          Upload PDFs, Word files or text. Each document is validated, parsed page by page, chunked
          with overlap and embedded. Answers are written from retrieved excerpts and cite the
          document and page they came from — or say plainly that the documents do not cover it.
        </p>
      </header>

      {noProvider ? (
        <Card className="border-bronze-200 bg-bronze-100/50">
          <CardBody className="flex items-start gap-2.5">
            <Icon name="shield" className="mt-0.5 size-4 shrink-0 text-bronze-600" />
            <div>
              <p className="text-xs font-semibold text-ink-900">No LLM provider is configured</p>
              <p className="mt-1 text-[11px] leading-relaxed text-taupe-600">
                Uploading, extraction, chunking, embeddings and retrieval all run without a key.
                Only answer generation is disabled, and the endpoint answers{" "}
                <code className="font-mono">503 llm_not_configured</code> instead of inventing an
                answer. Set <code className="font-mono">GEMINI_API_KEY</code> to enable it.
              </p>
            </div>
          </CardBody>
        </Card>
      ) : null}

      {status.error ? (
        <Card className="border-terracotta-500/25 bg-terracotta-100/60">
          <CardBody className="flex items-start gap-2.5">
            <Icon name="shield" className="mt-0.5 size-4 shrink-0 text-terracotta-500" />
            <div>
              <p className="text-xs font-semibold text-ink-900">
                The API is not reachable ({status.error.code})
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-taupe-600">
                Start the backend and refresh. Nothing on this page is cached or simulated.
              </p>
            </div>
          </CardBody>
        </Card>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-5">
          <UploadPanel
            onUpload={upload}
            uploading={uploading}
            error={uploadError}
            uploaded={uploaded}
            maxBytes={config.data?.limits.max_upload_bytes ?? FALLBACK_MAX_UPLOAD}
          />

          {deleteError ? <KnowledgeError error={deleteError} title="Delete failed" /> : null}

          <DocumentList
            data={documents.data}
            error={documents.error}
            loading={documents.loading}
            onRefresh={documents.refresh}
            onDelete={remove}
            deletingId={deletingId}
          />

          <AskPanel
            value={question}
            onChange={setQuestion}
            onSubmit={submit}
            submitting={submitting}
            disabled={askDisabled}
            disabledReason={disabledReason}
            examples={EXAMPLES}
          />

          <AnswerCard
            answer={answer}
            error={askError}
            loading={submitting}
            elapsedMs={elapsedMs}
          />
        </div>

        <div className="space-y-5">
          <HistoryPanel
            data={history.data}
            error={history.error}
            loading={history.loading}
            onRefresh={history.refresh}
          />
          <ConfigPanel
            data={config.data}
            error={config.error}
            loading={config.loading}
          />
        </div>
      </div>
    </div>
  );
}
