import { Badge } from "../../components/ui/Badge";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { OrderSummary } from "../../lib/api/types";
import { formatCurrency, formatDate, orderStatusLabels } from "../../lib/format";
import { EmptyBlock, LoadingBlock } from "./PanelState";

const ORDER_STATUS_TONE = {
  paid: "sage",
  delivered: "sage",
  shipped: "bronze",
  pending: "neutral",
  cancelled: "terracotta",
  refunded: "terracotta",
} as const;

export function RecentOrdersTable({
  orders,
  loading,
  currency,
}: {
  orders: OrderSummary[] | null;
  loading: boolean;
  currency: string;
}) {
  return (
    <Card>
      <CardHeader
        title="Recent orders"
        description="Latest six orders, newest first"
      />
      <CardBody className="px-0 py-0">
        {loading ? (
          <div className="px-5 py-4">
            <LoadingBlock label="Loading recent orders" rows={5} />
          </div>
        ) : !orders || orders.length === 0 ? (
          <div className="px-5 py-4">
            <EmptyBlock
              title="No orders yet"
              detail="Orders appear here after the NovaMart dataset is seeded."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse text-left">
              <thead>
                <tr className="border-b border-beige-200 text-[10px] uppercase tracking-wide text-taupe-500">
                  <th scope="col" className="px-5 py-2 font-medium">
                    Order
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Customer
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Date
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-5 py-2 text-right font-medium">
                    Total
                  </th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr
                    key={order.id}
                    className="border-b border-beige-200/60 last:border-b-0"
                  >
                    <td className="px-5 py-2.5 font-mono text-[11px] text-taupe-600">
                      #{order.id}
                    </td>
                    <td className="px-3 py-2.5 text-xs text-ink-800">
                      {order.customer_name}
                      <span className="ml-1 text-[10px] text-taupe-400">
                        #{order.customer_id}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-[11px] text-taupe-600 tabular-nums">
                      {formatDate(order.order_date)}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge tone={ORDER_STATUS_TONE[order.status]}>
                        {orderStatusLabels[order.status] ?? order.status}
                      </Badge>
                    </td>
                    <td className="px-5 py-2.5 text-right text-xs font-medium text-ink-900 tabular-nums">
                      {formatCurrency(order.total_amount, currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
