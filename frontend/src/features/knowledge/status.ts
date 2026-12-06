import type { AnswerStatus, DocumentStatus } from "../../lib/api/types";

type Tone = "neutral" | "bronze" | "sage" | "terracotta";

export const documentStatusMeta: Record<DocumentStatus, { label: string; tone: Tone }> = {
  processing: { label: "Indexing", tone: "bronze" },
  ready: { label: "Indexed", tone: "sage" },
  failed: { label: "Failed", tone: "terracotta" },
};

export const answerStatusMeta: Record<AnswerStatus, { label: string; tone: Tone }> = {
  answered: { label: "Grounded", tone: "sage" },
  insufficient_sources: { label: "Sources insufficient", tone: "bronze" },
  no_sources: { label: "No matching sources", tone: "neutral" },
  failed: { label: "Failed", tone: "terracotta" },
};

export const pipelineLabels: Record<string, string> = {
  embed_question: "Embed question",
  retrieve_chunks: "Retrieve chunks",
  generate_answer: "Generate answer",
};
