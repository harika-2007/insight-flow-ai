import type { CheckStatus, ServiceStatus } from "./api/types";

type Tone = "neutral" | "bronze" | "sage" | "terracotta";

export const checkLabels: Record<CheckStatus, { label: string; tone: Tone }> = {
  ok: { label: "Connected", tone: "sage" },
  not_configured: { label: "Not configured", tone: "neutral" },
  error: { label: "Unavailable", tone: "terracotta" },
};

export const serviceLabels: Record<ServiceStatus, { label: string; tone: Tone }> = {
  ready: { label: "Ready", tone: "sage" },
  degraded: { label: "Degraded", tone: "bronze" },
  error: { label: "Error", tone: "terracotta" },
};
