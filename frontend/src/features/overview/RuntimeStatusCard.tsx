import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { checkLabels, serviceLabels } from "../../lib/status";
import type { PlatformStatus } from "../../hooks/useReadiness";

function Fact({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="rounded-lg border border-beige-200 bg-ivory-50 px-4 py-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-taupe-500">{label}</p>
      <p className="mt-1 text-sm font-semibold text-ink-900">{value}</p>
      {hint ? <p className="mt-1 text-[11px] text-taupe-500">{hint}</p> : null}
    </div>
  );
}

export function RuntimeStatusCard({ status }: { status: PlatformStatus }) {
  const { readiness, error, loading, refresh } = status;
  const databaseCheck = readiness?.checks.database ?? "not_configured";
  const database = checkLabels[databaseCheck];
  const overall = readiness ? serviceLabels[readiness.status] : null;

  return (
    <Card>
      <CardHeader
        title="Runtime status"
        description="Read live from GET /api/health/ready — nothing here is mocked."
        action={
          <Button onClick={() => void refresh()} disabled={loading} aria-label="Refresh status">
            <Icon name="refresh" className={loading ? "size-3.5 animate-spin" : "size-3.5"} />
            Refresh
          </Button>
        }
      />
      <CardBody className="space-y-4">
        {loading && !readiness ? (
          <p className="text-xs text-taupe-500">Checking dependencies…</p>
        ) : error ? (
          <div className="rounded-lg border border-terracotta-500/25 bg-terracotta-100 px-4 py-3">
            <p className="text-xs font-semibold text-terracotta-500">
              Cannot reach the API ({error.code})
            </p>
            <p className="mt-1 text-xs text-taupe-600">{error.message}</p>
            {error.requestId ? (
              <p className="mt-2 font-mono text-[11px] text-taupe-500">
                request_id: {error.requestId}
              </p>
            ) : null}
          </div>
        ) : readiness ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              {overall ? <Badge tone={overall.tone}>Service · {overall.label}</Badge> : null}
              <Badge tone="neutral">Version {readiness.version}</Badge>
              {readiness.status === "degraded" ? (
                <span className="text-[11px] text-taupe-500">
                  A dependency is not configured yet.
                </span>
              ) : null}
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Fact label="API" value="Online" hint="FastAPI · /api" />
              <Fact
                label="PostgreSQL"
                value={database.label}
                hint={databaseCheck === "not_configured" ? "Set DATABASE_URL to enable" : undefined}
              />
              <Fact
                label="LLM provider"
                value={readiness.llm_configured ? "Configured" : "Not configured"}
                hint={
                  readiness.llm_configured
                    ? "Provider credentials present"
                    : "No API key present — AI features stay disabled"
                }
              />
            </div>
          </>
        ) : null}
      </CardBody>
    </Card>
  );
}
