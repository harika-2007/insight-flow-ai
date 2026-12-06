import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { KnowledgeConfig } from "../../lib/api/types";
import { formatBytes } from "../../lib/format";
import { KnowledgeError, KnowledgeSkeleton } from "./Feedback";

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-beige-200/70 py-1.5 last:border-b-0">
      <dt className="text-[11px] text-taupe-500">{label}</dt>
      <dd className="text-right text-[11px] font-medium tabular-nums text-ink-800">{value}</dd>
    </div>
  );
}

export function ConfigPanel({
  data,
  error,
  loading,
}: {
  data: KnowledgeConfig | null;
  error: ApiError | null;
  loading: boolean;
}) {
  return (
    <Card>
      <CardHeader
        title="Pipeline configuration"
        description="What is actually running, not what is planned."
        action={
          data ? (
            <Badge tone={data.embedding.semantic ? "sage" : "bronze"}>
              {data.embedding.semantic ? "Semantic" : "Lexical"}
            </Badge>
          ) : null
        }
      />
      <CardBody>
        {loading && !data ? (
          <KnowledgeSkeleton label="Loading configuration" rows={5} />
        ) : error ? (
          <KnowledgeError error={error} title="Could not load configuration" />
        ) : data ? (
          <div className="space-y-3">
            <dl>
              <Row label="Embeddings" value={data.embedding.provider} />
              <Row label="Embedding model" value={data.embedding.model} />
              <Row label="Dimensions" value={String(data.embedding.dimensions)} />
              <Row label="Vector store" value={data.vector_store.backend} />
              <Row
                label="Persistent"
                value={data.vector_store.persistent ? "yes" : "no — lost on restart"}
              />
              <Row label="Collection" value={data.vector_store.collection} />
              <Row label="Chunk size" value={`${data.limits.chunk_size} chars`} />
              <Row label="Chunk overlap" value={`${data.limits.chunk_overlap} chars`} />
              <Row label="Top chunks" value={String(data.limits.default_top_k)} />
              <Row label="Min similarity" value={data.limits.score_threshold.toFixed(2)} />
              <Row label="Upload limit" value={formatBytes(data.limits.max_upload_bytes)} />
            </dl>

            {!data.embedding.semantic ? (
              <p className="rounded-lg border border-bronze-200 bg-bronze-100/60 px-2.5 py-2 text-[10px] leading-relaxed text-taupe-600">
                No Gemini credential is configured, so embeddings are deterministic word-hash
                vectors: retrieval matches vocabulary rather than meaning. Set{" "}
                <code className="font-mono">GEMINI_API_KEY</code> to switch to semantic embeddings
                and re-index the documents.
              </p>
            ) : null}

            {!data.vector_store.persistent ? (
              <p className="rounded-lg border border-beige-300 bg-ivory-100 px-2.5 py-2 text-[10px] leading-relaxed text-taupe-600">
                Vectors live in memory because <code className="font-mono">QDRANT_URL</code> is not
                set. Uploads must be indexed again after a restart.
              </p>
            ) : null}
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}
