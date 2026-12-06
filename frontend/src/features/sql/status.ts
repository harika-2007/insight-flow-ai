import type { Intent, QueryStatus } from "../../lib/api/types";

type Tone = "neutral" | "bronze" | "sage" | "terracotta";

export const statusMeta: Record<QueryStatus, { label: string; tone: Tone }> = {
  succeeded: { label: "Answered", tone: "sage" },
  rejected: { label: "Blocked by guard", tone: "terracotta" },
  out_of_scope: { label: "Out of scope", tone: "neutral" },
  failed: { label: "Failed", tone: "terracotta" },
};

export const intentLabels: Record<Intent, string> = {
  data_question: "Data question",
  schema_question: "Schema question",
  out_of_scope: "Out of scope",
};

export const nodeLabels: Record<string, string> = {
  classify_intent: "Classified intent",
  retrieve_schema: "Retrieved schema",
  generate_sql: "Generated SQL",
  validate_sql: "Validated SQL",
  execute_sql: "Executed query",
  summarize_results: "Summarised result",
};
