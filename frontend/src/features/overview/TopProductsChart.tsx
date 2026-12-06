import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { TopProductsResponse } from "../../lib/api/types";
import { formatCurrency, formatPercent } from "../../lib/format";
import { EmptyBlock, LoadingBlock } from "./PanelState";

const AXIS_TICK = { fill: "#8a7663", fontSize: 11 };
const TOOLTIP_STYLE = {
  borderRadius: 10,
  border: "1px solid #e9dcc9",
  background: "#fffdf8",
  fontSize: 12,
  color: "#2e2723",
};

function shorten(name: string): string {
  return name.length > 22 ? `${name.slice(0, 21)}…` : name;
}

export function TopProductsChart({
  data,
  loading,
  currency,
}: {
  data: TopProductsResponse | null;
  loading: boolean;
  currency: string;
}) {
  const items = data?.items ?? [];
  const categories = data?.by_category ?? [];
  const series = items.map((item) => ({
    label: shorten(item.name),
    revenue: Number(item.revenue),
    units: item.units_sold,
  }));

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        title="Top products"
        description="Revenue by product across paid orders"
      />
      <CardBody className="flex-1 space-y-4">
        {loading ? (
          <LoadingBlock label="Loading top products" rows={5} />
        ) : series.length === 0 ? (
          <EmptyBlock
            title="No product sales yet"
            detail="Top products appear once paid orders exist in the dataset."
          />
        ) : (
          <div
            className="h-56 w-full"
            role="img"
            aria-label="Bar chart of the five highest revenue products"
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={series}
                layout="vertical"
                margin={{ top: 0, right: 12, bottom: 0, left: 0 }}
              >
                <CartesianGrid stroke="#e9dcc9" horizontal={false} />
                <XAxis
                  type="number"
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(value) =>
                    formatCurrency(Number(value), currency, { compact: true })
                  }
                />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={140}
                  tick={{ fill: "#6f5d4c", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  cursor={{ fill: "rgba(223, 208, 185, 0.35)" }}
                  formatter={(value) => [
                    formatCurrency(Number(value), currency),
                    "Revenue",
                  ]}
                />
                <Bar dataKey="revenue" fill="#ac7440" radius={[0, 6, 6, 0]} barSize={14} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {categories.length > 0 ? (
          <div className="space-y-2 border-t border-beige-200/80 pt-3">
            <p className="text-[11px] font-medium uppercase tracking-wide text-taupe-500">
              Revenue by category
            </p>
            {categories.map((category) => (
              <div key={category.category} className="space-y-1">
                <div className="flex items-baseline justify-between gap-2 text-[11px]">
                  <span className="text-ink-700">{category.category}</span>
                  <span className="text-taupe-500 tabular-nums">
                    {formatPercent(category.share)} ·{" "}
                    {formatCurrency(category.revenue, currency, { compact: true })}
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-beige-200">
                  <div
                    className="h-full rounded-full bg-bronze-400"
                    style={{ width: `${Math.max(category.share * 100, 2)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}
