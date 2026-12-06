import { useCallback } from "react";

import { analyticsApi, ordersApi } from "../lib/api/endpoints";
import type {
  CustomerSegmentsResponse,
  OrderSummary,
  OverviewResponse,
  Paginated,
  RevenueResponse,
  TopProductsResponse,
} from "../lib/api/types";
import { useApiResource, type ResourceState } from "./useApiResource";

export interface DashboardData {
  overview: OverviewResponse;
  revenue: RevenueResponse;
  topProducts: TopProductsResponse;
  segments: CustomerSegmentsResponse;
  recentOrders: Paginated<OrderSummary>;
}

const REVENUE_MONTHS = 12;
const TOP_PRODUCTS = 5;
const RECENT_ORDERS = 6;

/**
 * One request per panel, issued in parallel.
 * The whole dashboard shares a single loading/error state because every panel
 * needs the seeded dataset; a partial render would imply data that is missing.
 */
export function useDashboard(): ResourceState<DashboardData> {
  const loader = useCallback(async (): Promise<DashboardData> => {
    const [overview, revenue, topProducts, segments, recentOrders] = await Promise.all([
      analyticsApi.overview(),
      analyticsApi.revenue(REVENUE_MONTHS),
      analyticsApi.topProducts(TOP_PRODUCTS),
      analyticsApi.customerSegments(),
      ordersApi.recent(RECENT_ORDERS),
    ]);
    return { overview, revenue, topProducts, segments, recentOrders };
  }, []);

  return useApiResource(loader);
}
