import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { HistoryResponse } from "../../lib/api/types";
import { formatDateTime, formatDuration } from "../../lib/format";
import { SqlEmpty, SqlError, SqlSkeleton } from "./Feedback";
import { statusMeta } from "./status";

export function HistoryPanel({
  data,
  error,
  loading,
  onRefresh,
}: {
  data: HistoryResponse | null;
  error: ApiError | null;
  loading: boolean;
  onRefresh: () => void;
}) {
  const items = data?.items ?? [];

  return (
    <Card>
      <CardHeader
        title="Query history"
        description={
          data
            ? `${data.total} run${data.total === 1 ? "" : "s"} stored · newest first`
            : "Latest runs, newest first"
        }
        action={
          <Button variant="ghost" onClick={onRefresh} disabled={loading}>
            Refresh
          </Button>
        }
      />
      <CardBody>
        {loading && !data ? (
          <SqlSkeleton label="Loading query history" rows={4} />
        ) : error ? (
          <SqlError error={error} title="Could not load history" />
        ) : items.length === 0 ? (
          <SqlEmpty
            title="No questions yet"
            detail="Every run is stored here, including questions the guard blocked."
          />
        ) : (
          <ul className="space-y-2">
            {items.map((item) => {
              const meta = statusMeta[item.status];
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
                    {item.row_count} rows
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
