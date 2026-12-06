import { apiRequest } from "./client";
import type {
  AskResponse,
  CustomerSegmentsResponse,
  DeleteDocumentResponse,
  HistoryResponse,
  KnowledgeAnswer,
  KnowledgeConfig,
  KnowledgeDocument,
  KnowledgeDocumentList,
  KnowledgeHistoryResponse,
  LivenessResponse,
  OrderSummary,
  OverviewResponse,
  Paginated,
  ReadinessResponse,
  RevenueResponse,
  SchemaCatalogResponse,
  TopProductsResponse,
} from "./types";

function withQuery(
  path: string,
  params: Record<string, string | number | boolean | undefined>,
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `${path}?${query}` : path;
}

export const healthApi = {
  live: () => apiRequest<LivenessResponse>("/health/live"),
  ready: () => apiRequest<ReadinessResponse>("/health/ready"),
};

export const analyticsApi = {
  overview: () => apiRequest<OverviewResponse>("/v1/analytics/overview"),
  revenue: (months = 12) =>
    apiRequest<RevenueResponse>(withQuery("/v1/analytics/revenue", { months })),
  topProducts: (limit = 5) =>
    apiRequest<TopProductsResponse>(withQuery("/v1/analytics/top-products", { limit })),
  customerSegments: () =>
    apiRequest<CustomerSegmentsResponse>("/v1/analytics/customer-segments"),
};

export const ordersApi = {
  recent: (limit = 6) =>
    apiRequest<Paginated<OrderSummary>>(
      withQuery("/v1/orders", { page_size: limit, sort: "order_date", order: "desc" }),
    ),
};

export const knowledgeApi = {
  config: () => apiRequest<KnowledgeConfig>("/v1/knowledge/config"),
  documents: (limit = 50) =>
    apiRequest<KnowledgeDocumentList>(withQuery("/v1/knowledge/documents", { limit })),
  upload: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return apiRequest<KnowledgeDocument>("/v1/knowledge/upload", {
      method: "POST",
      body,
    });
  },
  remove: (documentId: number) =>
    apiRequest<DeleteDocumentResponse>(`/v1/knowledge/documents/${documentId}`, {
      method: "DELETE",
    }),
  ask: (question: string) =>
    apiRequest<KnowledgeAnswer>("/v1/knowledge/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  history: (limit = 8) =>
    apiRequest<KnowledgeHistoryResponse>(withQuery("/v1/knowledge/history", { limit })),
};

export const sqlApi = {
  ask: (question: string) =>
    apiRequest<AskResponse>("/v1/sql/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  history: (limit = 8) =>
    apiRequest<HistoryResponse>(withQuery("/v1/sql/history", { limit })),
  schema: () => apiRequest<SchemaCatalogResponse>("/v1/sql/schema"),
};
