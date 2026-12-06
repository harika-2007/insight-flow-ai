import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import type { ApiError } from "../../lib/api/client";
import type { SchemaCatalogResponse } from "../../lib/api/types";
import { SqlEmpty, SqlError, SqlSkeleton } from "./Feedback";

export function GuardrailsPanel({
  data,
  error,
  loading,
}: {
  data: SchemaCatalogResponse | null;
  error: ApiError | null;
  loading: boolean;
}) {
  const limits = data?.limits;

  return (
    <Card>
      <CardHeader
        title="Guardrails"
        description="Enforced on every generated statement, not by prompt alone."
      />
      <CardBody className="space-y-3">
        {loading && !data ? (
          <SqlSkeleton label="Loading guardrails" rows={4} />
        ) : error ? (
          <SqlError error={error} title="Could not load the schema" />
        ) : !data || !limits ? (
          <SqlEmpty title="Schema unavailable" detail="The approved catalogue could not be read." />
        ) : (
          <>
            <ul className="space-y-1.5">
              {[
                "SELECT only · one statement per request",
                `${limits.default_row_limit} row default · ${limits.max_rows} rows maximum`,
                `${limits.statement_timeout_ms} ms statement timeout`,
                limits.read_only_role
                  ? "Dedicated SELECT-only database role"
                  : "READ ONLY transaction on the application role",
              ].map((rule) => (
                <li key={rule} className="flex items-start gap-1.5 text-[11px] text-taupe-600">
                  <Icon name="shield" className="mt-0.5 size-3.5 shrink-0 text-bronze-600" />
                  <span>{rule}</span>
                </li>
              ))}
            </ul>

            <div className="border-t border-beige-200/80 pt-2.5">
              <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
                Approved tables
              </p>
              <ul className="mt-1.5 space-y-1">
                {data.tables.map((table) => (
                  <li
                    key={table.name}
                    className="flex items-center justify-between gap-2 text-[11px]"
                    title={table.description}
                  >
                    <span className="font-mono text-ink-700">{table.name}</span>
                    <span className="tabular-nums text-taupe-500">
                      {table.columns.length} cols
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </>
        )}
      </CardBody>
    </Card>
  );
}
