import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Icon } from "../../components/ui/Icon";
import type { PlatformStatus } from "../../hooks/useReadiness";
import { useDashboard } from "../../hooks/useDashboard";
import { formatCurrency, formatDate, formatNumber } from "../../lib/format";
import { KpiCard, KpiSkeleton } from "./KpiCard";
import { ErrorBlock } from "./PanelState";
import { RecentOrdersTable } from "./RecentOrdersTable";
import { RevenueChart } from "./RevenueChart";
import { RuntimeStatusCard } from "./RuntimeStatusCard";
import { SegmentsChart } from "./SegmentsChart";
import { SupportSummary } from "./SupportSummary";
import { TopProductsChart } from "./TopProductsChart";

export function OverviewPage({ status }: { status: PlatformStatus }) {
  const { data, error, loading, refresh } = useDashboard();
  const metrics = data?.overview.metrics ?? null;
  const currency = data?.overview.currency ?? "USD";
  const company = data?.overview.company ?? "NovaMart";
  const isDatasetEmpty = metrics !== null && metrics.total_orders === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-bronze-600">
            {company} · business overview
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink-900 sm:text-3xl">
            Store performance, straight from PostgreSQL.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-taupe-600">
            Every figure below is computed from the seeded NovaMart dataset by the
            analytics API. Revenue counts paid, shipped and delivered orders only.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {data?.overview.latest_order ? (
            <Badge tone="neutral">
              Data as of {formatDate(data.overview.latest_order)}
            </Badge>
          ) : null}
          <Button onClick={refresh} disabled={loading} aria-label="Refresh business data">
            <Icon name="refresh" className={loading ? "size-3.5 animate-spin" : "size-3.5"} />
            Refresh
          </Button>
        </div>
      </div>

      {error ? <ErrorBlock error={error} onRetry={refresh} /> : null}

      {isDatasetEmpty ? (
        <div className="rounded-lg border border-bronze-200 bg-bronze-100 px-4 py-3">
          <p className="text-xs font-semibold text-bronze-600">The dataset is empty</p>
          <p className="mt-1 text-xs leading-relaxed text-taupe-600">
            Run <code className="font-mono text-[11px]">uv run python -m scripts.seed</code>{" "}
            in <code className="font-mono text-[11px]">backend/</code> to load the
            deterministic NovaMart dataset.
          </p>
        </div>
      ) : null}

      <section aria-label="Key performance indicators">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {loading ? (
            Array.from({ length: 4 }, (_, index) => <KpiSkeleton key={index} />)
          ) : metrics ? (
            <>
              <KpiCard
                label="Total revenue"
                value={formatCurrency(metrics.total_revenue, currency)}
                hint="Paid, shipped and delivered orders"
              />
              <KpiCard
                label="Paid orders"
                value={formatNumber(metrics.paid_orders)}
                hint={`${formatNumber(metrics.total_orders)} orders placed in total`}
              />
              <KpiCard
                label="Average order value"
                value={formatCurrency(metrics.average_order_value, currency)}
                hint={`Revenue ÷ ${formatNumber(metrics.paid_orders)} paid orders`}
              />
              <KpiCard
                label="Customers"
                value={formatNumber(metrics.total_customers)}
                hint={`${formatCurrency(metrics.revenue_per_customer, currency)} revenue per customer`}
              />
            </>
          ) : null}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1.55fr_1fr]">
        <RevenueChart data={data?.revenue ?? null} loading={loading} currency={currency} />
        <SegmentsChart data={data?.segments ?? null} loading={loading} currency={currency} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <TopProductsChart
          data={data?.topProducts ?? null}
          loading={loading}
          currency={currency}
        />
        <SupportSummary overview={data?.overview ?? null} loading={loading} />
      </div>

      <RecentOrdersTable
        orders={data?.recentOrders.items ?? null}
        loading={loading}
        currency={currency}
      />

      <RuntimeStatusCard status={status} />
    </div>
  );
}
