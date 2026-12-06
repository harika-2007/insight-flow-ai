/**
 * API contracts mirrored from the backend Pydantic schemas.
 *
 * These are hand-maintained in this milestone. A later milestone generates them
 * from the FastAPI OpenAPI document so the two cannot drift.
 *
 * Money is typed as `string` on purpose: the API sends fixed-point decimals
 * (for example "139575.50") so totals never pass through a binary float.
 */

export type ServiceStatus = "ready" | "degraded" | "error";
export type CheckStatus = "ok" | "not_configured" | "error";
export type Environment = "development" | "test" | "staging" | "production";

export interface LivenessResponse {
  status: "ok";
  service: string;
  version: string;
  environment: Environment;
}

export interface ReadinessResponse {
  status: ServiceStatus;
  version: string;
  checks: Record<string, CheckStatus>;
  llm_configured: boolean;
}

/** Shape of every non-2xx response body. */
export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    request_id: string;
    details: unknown;
  };
}

// --- Business vocabulary ---------------------------------------------------

export type CustomerSegment = "consumer" | "home_office" | "small_business" | "corporate";

export type OrderStatus =
  | "pending"
  | "paid"
  | "shipped"
  | "delivered"
  | "cancelled"
  | "refunded";

export type SupportPriority = "low" | "medium" | "high" | "urgent";

export type SupportStatus = "open" | "in_progress" | "resolved" | "closed";

// --- Pagination ------------------------------------------------------------

export interface PageMeta {
  page: number;
  page_size: number;
  total: number;
  pages: number;
  has_next: boolean;
  has_previous: boolean;
}

export interface Paginated<TItem> {
  items: TItem[];
  pagination: PageMeta;
}

// --- Business records ------------------------------------------------------

export interface CustomerSummary {
  id: number;
  full_name: string;
  email: string;
  city: string;
  registration_date: string;
  customer_segment: CustomerSegment;
  created_at: string;
}

export interface ProductSummary {
  id: number;
  name: string;
  category: string;
  description: string;
  unit_price: string;
  stock_quantity: number;
  created_at: string;
}

export interface OrderSummary {
  id: number;
  customer_id: number;
  customer_name: string;
  order_date: string;
  status: OrderStatus;
  total_amount: string;
}

export interface SupportTicketSummary {
  id: number;
  customer_id: number;
  customer_name: string;
  subject: string;
  category: string;
  priority: SupportPriority;
  status: SupportStatus;
  created_at: string;
}

// --- Analytics -------------------------------------------------------------

export interface OverviewMetrics {
  total_revenue: string;
  paid_orders: number;
  total_orders: number;
  total_customers: number;
  total_products: number;
  average_order_value: string;
  revenue_per_customer: string;
  total_support_tickets: number;
  open_support_tickets: number;
}

export interface OrderStatusCount {
  status: OrderStatus;
  count: number;
}

export interface TicketStatusCount {
  status: SupportStatus;
  count: number;
}

export interface OverviewResponse {
  company: string;
  currency: string;
  latest_order: string | null;
  metrics: OverviewMetrics;
  orders_by_status: OrderStatusCount[];
  support_tickets_by_status: TicketStatusCount[];
}

export interface RevenueWindow {
  start: string;
  end: string;
}

export interface RevenuePoint {
  period: string;
  revenue: string;
  orders: number;
  average_order_value: string;
}

export interface RevenueResponse {
  currency: string;
  granularity: "month";
  window: RevenueWindow | null;
  points: RevenuePoint[];
  total_revenue: string;
  paid_orders: number;
}

export interface ProductSales {
  product_id: number;
  name: string;
  category: string;
  units_sold: number;
  revenue: string;
}

export interface CategoryRevenue {
  category: string;
  units_sold: number;
  revenue: string;
  share: number;
}

export interface TopProductsResponse {
  currency: string;
  limit: number;
  items: ProductSales[];
  by_category: CategoryRevenue[];
}

export interface SegmentBreakdown {
  segment: CustomerSegment;
  customer_count: number;
  share: number;
  revenue: string;
  average_revenue_per_customer: string;
}

export interface CustomerSegmentsResponse {
  currency: string;
  total_customers: number;
  items: SegmentBreakdown[];
}

// --- Knowledge intelligence -----------------------------------------------

export type DocumentStatus = "processing" | "ready" | "failed";
export type AnswerStatus =
  | "answered"
  | "insufficient_sources"
  | "no_sources"
  | "failed";

export interface KnowledgeDocument {
  id: number;
  filename: string;
  content_type: string;
  byte_size: number;
  checksum: string;
  status: DocumentStatus;
  page_count: number;
  chunk_count: number;
  char_count: number;
  embedding_provider: string | null;
  embedding_model: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface KnowledgeDocumentList {
  items: KnowledgeDocument[];
  total: number;
  ready_count: number;
}

export interface DeleteDocumentResponse {
  document_id: number;
  deleted: boolean;
  vectors_deleted: number;
  filename: string;
}

export interface SourceReference {
  number: number;
  document_id: number;
  document_name: string;
  page_number: number | null;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface RetrievalStep {
  node: string;
  status: "completed" | "failed";
  duration_ms: number;
  detail: string | null;
}

export interface KnowledgeAnswer {
  question: string;
  status: AnswerStatus;
  answer: string;
  grounded: boolean;
  citations: SourceReference[];
  source_count: number;
  top_score: number | null;
  embedding_provider: string;
  embedding_model: string;
  vector_backend: string;
  model: string | null;
  retrieval_duration_ms: number;
  generation_duration_ms: number;
  total_duration_ms: number;
  trace: RetrievalStep[];
  created_at: string;
}

export interface KnowledgeHistoryEntry {
  id: number;
  question: string;
  status: AnswerStatus;
  answer: string | null;
  grounded: boolean;
  citation_count: number;
  source_count: number;
  top_score: number | null;
  duration_ms: number | null;
  embedding_provider: string | null;
  error_code: string | null;
  created_at: string;
}

export interface KnowledgeHistoryResponse {
  items: KnowledgeHistoryEntry[];
  total: number;
}

export interface KnowledgeConfig {
  llm_configured: boolean;
  embedding: {
    provider: string;
    model: string;
    dimensions: number;
    semantic: boolean;
  };
  vector_store: {
    backend: string;
    persistent: boolean;
    collection: string;
    configured: boolean;
  };
  limits: {
    max_upload_bytes: number;
    chunk_size: number;
    chunk_overlap: number;
    default_top_k: number;
    max_top_k: number;
    score_threshold: number;
  };
}

// --- SQL intelligence ------------------------------------------------------

/** One cell of a query result. Money arrives as a fixed-point string. */
export type SqlValue = number | string | boolean | null;

export type Intent = "data_question" | "schema_question" | "out_of_scope";
export type QueryStatus = "succeeded" | "rejected" | "out_of_scope" | "failed";
export type ValidationStatus = "valid" | "rejected" | "not_run";
export type ChartType = "bar" | "line" | "pie" | "table";

export interface ValidationIssue {
  code: string;
  message: string;
}

export interface SQLValidation {
  status: ValidationStatus;
  statement_type: string | null;
  tables: string[];
  issues: ValidationIssue[];
}

export interface QueryResult {
  columns: string[];
  rows: SqlValue[][];
  row_count: number;
  truncated: boolean;
}

export interface ChartHint {
  type: ChartType;
  x_axis: string | null;
  y_axis: string[];
}

export interface AgentStep {
  node: string;
  status: "completed" | "failed";
  duration_ms: number;
  detail: string | null;
}

export interface AskResponse {
  question: string;
  intent: Intent;
  status: QueryStatus;
  sql: string | null;
  validation: SQLValidation;
  result: QueryResult | null;
  execution_duration_ms: number;
  explanation: string;
  chart: ChartHint;
  trace: AgentStep[];
  created_at: string;
}

export interface HistoryEntry {
  id: number;
  question: string;
  status: QueryStatus;
  intent: Intent | null;
  sql: string | null;
  row_count: number;
  duration_ms: number | null;
  explanation: string | null;
  chart_type: ChartType | null;
  error_code: string | null;
  created_at: string;
}

export interface HistoryResponse {
  items: HistoryEntry[];
  total: number;
}

export interface SchemaColumn {
  name: string;
  type: string;
  description: string;
}

export interface SchemaTable {
  name: string;
  description: string;
  primary_key: string[];
  columns: SchemaColumn[];
}

export interface SchemaRelationship {
  table: string;
  column: string;
  references_table: string;
  references_column: string;
  description: string;
}

export interface SchemaLimits {
  dialect: "postgres";
  default_row_limit: number;
  max_rows: number;
  statement_timeout_ms: number;
  read_only_role: boolean;
}

export interface SchemaCatalogResponse {
  tables: SchemaTable[];
  relationships: SchemaRelationship[];
  limits: SchemaLimits;
}
