import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { OverviewResponse } from "../../lib/api/types";
import { formatNumber, formatPercent, ticketStatusLabels } from "../../lib/format";
import { EmptyBlock, LoadingBlock } from "./PanelState";

const STATUS_FILL: Record<string, string> = {
  open: "#a2543f",
  in_progress: "#c58e55",
  resolved: "#6f7f5f",
  closed: "#a6927c",
};

export function SupportSummary({
  overview,
  loading,
}: {
  overview: OverviewResponse | null;
  loading: boolean;
}) {
  const statuses = overview?.support_tickets_by_status ?? [];
  const total = overview?.metrics.total_support_tickets ?? 0;
  const open = overview?.metrics.open_support_tickets ?? 0;

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        title="Support tickets"
        description="Current queue and lifetime distribution"
      />
      <CardBody className="flex-1 space-y-4">
        {loading ? (
          <LoadingBlock label="Loading support tickets" rows={4} />
        ) : total === 0 ? (
          <EmptyBlock
            title="No support tickets"
            detail="Ticket distribution appears after the dataset is seeded."
          />
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg border border-beige-200 bg-ivory-50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-taupe-500">
                  Open queue
                </p>
                <p className="mt-0.5 text-lg font-semibold text-ink-900 tabular-nums">
                  {formatNumber(open)}
                </p>
              </div>
              <div className="rounded-lg border border-beige-200 bg-ivory-50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-taupe-500">
                  Total tickets
                </p>
                <p className="mt-0.5 text-lg font-semibold text-ink-900 tabular-nums">
                  {formatNumber(total)}
                </p>
              </div>
            </div>

            <div className="space-y-2.5">
              {statuses.map((row) => (
                <div key={row.status} className="space-y-1">
                  <div className="flex items-baseline justify-between text-[11px]">
                    <span className="text-ink-700">
                      {ticketStatusLabels[row.status] ?? row.status}
                    </span>
                    <span className="text-taupe-500 tabular-nums">
                      {row.count} · {formatPercent(row.count / total, 0)}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-beige-200">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${Math.max((row.count / total) * 100, 2)}%`,
                        backgroundColor: STATUS_FILL[row.status] ?? "#a6927c",
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
            <p className="text-[11px] leading-relaxed text-taupe-500">
              Open includes tickets that are open or in progress. No ticket is
              auto-resolved by the platform.
            </p>
          </>
        )}
      </CardBody>
    </Card>
  );
}
