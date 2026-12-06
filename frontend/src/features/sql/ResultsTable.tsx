import type { QueryResult, SqlValue } from "../../lib/api/types";
import { formatNumber } from "../../lib/format";

function isNumeric(value: SqlValue): boolean {
  if (typeof value === "number") return true;
  return typeof value === "string" && /^-?\d+(\.\d+)?$/.test(value);
}

function formatCell(value: SqlValue): string {
  if (value === null) return "—";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") return formatNumber(value);
  return value.length > 140 ? `${value.slice(0, 137)}…` : value;
}

export function ResultsTable({ result }: { result: QueryResult }) {
  const numericColumns = result.columns.map((_, index) =>
    result.rows.some((row) => isNumeric(row[index] ?? null)),
  );

  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
          Results
        </h3>
        <span className="text-[10px] tabular-nums text-taupe-500">
          {result.row_count} row{result.row_count === 1 ? "" : "s"}
          {result.truncated ? " · truncated by row limit" : ""}
        </span>
      </div>

      {result.rows.length === 0 ? (
        <p className="rounded-lg border border-dashed border-beige-300 bg-ivory-50 px-3 py-4 text-center text-[11px] text-taupe-500">
          The query ran successfully and returned no rows.
        </p>
      ) : (
        <div className="max-h-80 overflow-auto rounded-lg border border-beige-200">
          <table className="w-full border-collapse text-[11px]">
            <thead className="sticky top-0 bg-ivory-100">
              <tr>
                {result.columns.map((column, index) => (
                  <th
                    key={`${column}-${index}`}
                    scope="col"
                    className={`whitespace-nowrap border-b border-beige-200 px-2.5 py-2 font-semibold text-taupe-600 ${
                      numericColumns[index] ? "text-right" : "text-left"
                    }`}
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.rows.map((row, rowIndex) => (
                <tr key={rowIndex} className="border-b border-beige-200/60 last:border-0">
                  {row.map((cell, cellIndex) => (
                    <td
                      key={cellIndex}
                      className={`whitespace-nowrap px-2.5 py-1.5 text-ink-800 ${
                        numericColumns[cellIndex] ? "text-right tabular-nums" : "text-left"
                      } ${cell === null ? "text-taupe-400" : ""}`}
                    >
                      {formatCell(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
