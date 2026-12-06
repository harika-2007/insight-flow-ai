import { useState } from "react";

import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import type { ApiError } from "../../lib/api/client";
import type { KnowledgeDocumentList } from "../../lib/api/types";
import { formatBytes, formatDateTime } from "../../lib/format";
import { KnowledgeEmpty, KnowledgeError, KnowledgeSkeleton } from "./Feedback";
import { documentStatusMeta } from "./status";

export function DocumentList({
  data,
  error,
  loading,
  onRefresh,
  onDelete,
  deletingId,
}: {
  data: KnowledgeDocumentList | null;
  error: ApiError | null;
  loading: boolean;
  onRefresh: () => void;
  onDelete: (documentId: number) => void;
  deletingId: number | null;
}) {
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const items = data?.items ?? [];

  return (
    <Card>
      <CardHeader
        title="Documents"
        description={
          data
            ? `${data.total} stored · ${data.ready_count} indexed and searchable`
            : "Everything in the knowledge base"
        }
        action={
          <Button variant="ghost" onClick={onRefresh} disabled={loading}>
            <Icon name="refresh" className="size-3.5" />
            Refresh
          </Button>
        }
      />
      <CardBody>
        {loading && !data ? (
          <KnowledgeSkeleton label="Loading documents" rows={4} />
        ) : error ? (
          <KnowledgeError error={error} title="Could not load documents" />
        ) : items.length === 0 ? (
          <KnowledgeEmpty
            title="No documents yet"
            detail="Upload a policy, handbook or report and it becomes searchable once indexed."
          />
        ) : (
          <ul className="space-y-2">
            {items.map((document) => {
              const meta = documentStatusMeta[document.status];
              const confirming = confirmId === document.id;
              return (
                <li
                  key={document.id}
                  className="rounded-lg border border-beige-200 bg-ivory-50/70 px-3 py-2"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-[12px] font-medium text-ink-800">
                        {document.filename}
                      </p>
                      <p className="mt-0.5 text-[10px] tabular-nums text-taupe-500">
                        {formatBytes(document.byte_size)} · {document.page_count} page
                        {document.page_count === 1 ? "" : "s"} · {document.chunk_count} chunk
                        {document.chunk_count === 1 ? "" : "s"} ·{" "}
                        {formatDateTime(document.created_at)}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                      {confirming ? (
                        <>
                          <Button
                            variant="primary"
                            onClick={() => {
                              onDelete(document.id);
                              setConfirmId(null);
                            }}
                            disabled={deletingId === document.id}
                          >
                            {deletingId === document.id ? "Deleting…" : "Confirm"}
                          </Button>
                          <Button variant="ghost" onClick={() => setConfirmId(null)}>
                            Cancel
                          </Button>
                        </>
                      ) : (
                        <Button
                          variant="ghost"
                          onClick={() => setConfirmId(document.id)}
                          disabled={deletingId !== null}
                        >
                          Delete
                        </Button>
                      )}
                    </div>
                  </div>
                  {document.error_message ? (
                    <p className="mt-1.5 rounded border border-terracotta-500/20 bg-terracotta-100/60 px-2 py-1 text-[10px] leading-relaxed text-terracotta-500">
                      {document.error_code}: {document.error_message}
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}
