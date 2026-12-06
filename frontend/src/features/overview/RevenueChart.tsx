import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { RevenueResponse } from "../../lib/api/types";
import { formatCurrency, formatShortMonth } from "../../lib/format";
import { EmptyBlock, LoadingBlock } from "./PanelState";

const AXIS_TICK = { fill: "#8a7663", fontSize: 11 };
const TOOLTIP_STYLE = {
  borderRadius: 10,
  border: "1px solid #e9dcc9",
  background: "#fffdf8",
  fontSize: 12,
  color: "#2e2723",
};

export function RevenueChart({
  data,
  loading,
  currency,
}: {
  data: RevenueResponse | null;
  loading: boolean;
  currency: string;
}) {
  const points = data?.points ?? [];
  const series = points.map((point) => ({
    period: formatShortMonth(point.period),
    revenue: Number(point.revenue),
    orders: point.orders,
  }));

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        title="Monthly revenue"
        description={
          data?.window
            ? `${formatShortMonth(`${data.window.start}-01`)} – ${formatShortMonth(`${data.window.end}-01`)} · paid, shipped and delivered orders`
            : "Paid, shipped and delivered orders only"
        }
        action={<Badge tone="bronze">{data ? formatCurrency(data.total_revenue, currency, { compact: true }) : "—"}</Badge>}
      />
      <CardBody className="flex-1">
        {loading ? (
          <LoadingBlock label="Loading monthly revenue" rows={4} />
        ) : series.length === 0 ? (
          <EmptyBlock
            title="No revenue recorded"
            detail="Seed the NovaMart dataset to populate the monthly revenue trend."
          />
        ) : (
          <div
            className="h-60 w-full"
            role="img"
            aria-label="Monthly revenue trend for the last twelve months"
          >
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <defs>
                  <linearGradient id="revenue-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#ac7440" stopOpacity={0.32} />
                    <stop offset="100%" stopColor="#ac7440" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#e9dcc9" vertical={false} />
                <XAxis
                  dataKey="period"
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  interval="preserveStartEnd"
                />
                <YAxis
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  width={58}
                  tickFormatter={(value) =>
                    formatCurrency(Number(value), currency, { compact: true })
                  }
                />
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  cursor={{ stroke: "#c2b09b", strokeDasharray: "3 3" }}
                  formatter={(value) => [
                    formatCurrency(Number(value), currency),
                    "Revenue",
                  ]}
                />
                <Area
                  type="monotone"
                  dataKey="revenue"
                  stroke="#8f5c30"
                  strokeWidth={2}
                  fill="url(#revenue-fill)"
                  activeDot={{ r: 4, fill: "#8f5c30" }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
