import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { KnowledgeHistoryResponse } from "../../lib/api/types";
import { formatDateTime, formatDuration } from "../../lib/format";
import { KnowledgeEmpty, KnowledgeError, KnowledgeSkeleton } from "./Feedback";
import { answerStatusMeta } from "./status";

export function HistoryPanel({
  data,
  error,
  loading,
  onRefresh,
}: {
  data: KnowledgeHistoryResponse | null;
  error: ApiError | null;
  loading: boolean;
  onRefresh: () => void;
}) {
  const items = data?.items ?? [];

  return (
    <Card>
      <CardHeader
        title="Question history"
        description={
          data
            ? `${data.total} question${data.total === 1 ? "" : "s"} stored · newest first`
            : "Recent questions, newest first"
        }
        action={
          <Button variant="ghost" onClick={onRefresh} disabled={loading}>
            Refresh
          </Button>
        }
      />
      <CardBody>
        {loading && !data ? (
          <KnowledgeSkeleton label="Loading question history" rows={4} />
        ) : error ? (
          <KnowledgeError error={error} title="Could not load history" />
        ) : items.length === 0 ? (
          <KnowledgeEmpty
            title="No questions yet"
            detail="Every run is stored here, including runs where the sources were insufficient."
          />
        ) : (
          <ul className="space-y-2">
            {items.map((item) => {
              const meta = answerStatusMeta[item.status];
              return (
                <li
                  key={item.id}
                  className="rounded-lg border border-beige-200 bg-ivory-50/70 px-2.5 py-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-[11px] font-medium leading-snug text-ink-800">
                      {item.question}
                    </p>
                    <Badge tone={meta.tone} className="shrink-0">
                      {meta.label}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[10px] tabular-nums text-taupe-500">
                    {item.citation_count} citation{item.citation_count === 1 ? "" : "s"} ·{" "}
                    {item.source_count} source{item.source_count === 1 ? "" : "s"}
                    {item.duration_ms === null ? "" : ` · ${formatDuration(item.duration_ms)}`}
                    {` · ${formatDateTime(item.created_at)}`}
                  </p>
                </li>
              );
            })}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}
