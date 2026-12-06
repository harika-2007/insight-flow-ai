import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { CustomerSegmentsResponse } from "../../lib/api/types";
import { formatCurrency, formatPercent, segmentLabels } from "../../lib/format";
import { EmptyBlock, LoadingBlock } from "./PanelState";

const SEGMENT_COLOURS = ["#ac7440", "#6f7f5f", "#a6927c", "#a2543f"];

export function SegmentsChart({
  data,
  loading,
  currency,
}: {
  data: CustomerSegmentsResponse | null;
  loading: boolean;
  currency: string;
}) {
  const items = data?.items ?? [];
  const series = items.map((item) => ({
    name: segmentLabels[item.segment] ?? item.segment,
    value: item.customer_count,
    share: item.share,
    revenue: item.revenue,
  }));

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        title="Customer segments"
        description="Distribution and revenue contribution"
      />
      <CardBody className="flex-1">
        {loading ? (
          <LoadingBlock label="Loading customer segments" rows={4} />
        ) : series.length === 0 ? (
          <EmptyBlock
            title="No customers yet"
            detail="Segment distribution appears once the dataset is seeded."
          />
        ) : (
          <div className="flex flex-col items-center gap-4 sm:flex-row">
            <div
              className="h-40 w-40 shrink-0"
              role="img"
              aria-label="Donut chart of customers by segment"
            >
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={series}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={46}
                    outerRadius={70}
                    paddingAngle={2}
                    stroke="none"
                  >
                    {series.map((entry, index) => (
                      <Cell
                        key={entry.name}
                        fill={SEGMENT_COLOURS[index % SEGMENT_COLOURS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      borderRadius: 10,
                      border: "1px solid #e9dcc9",
                      background: "#fffdf8",
                      fontSize: 12,
                      color: "#2e2723",
                    }}
                    formatter={(value) => [`${Number(value)} customers`, "Segment"]}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <ul className="w-full space-y-2">
              {series.map((entry, index) => (
                <li key={entry.name} className="flex items-center gap-2 text-[11px]">
                  <span
                    className="size-2 shrink-0 rounded-full"
                    style={{
                      backgroundColor: SEGMENT_COLOURS[index % SEGMENT_COLOURS.length],
                    }}
                    aria-hidden="true"
                  />
                  <span className="flex-1 text-ink-700">{entry.name}</span>
                  <span className="text-taupe-500 tabular-nums">
                    {entry.value} · {formatPercent(entry.share, 0)}
                  </span>
                  <span className="w-16 text-right font-medium text-ink-800 tabular-nums">
                    {formatCurrency(entry.revenue, currency, { compact: true })}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
