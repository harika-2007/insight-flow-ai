import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartHint, QueryResult } from "../../lib/api/types";
import { formatNumber } from "../../lib/format";

const COLOURS = ["#ac7440", "#6f7f5f", "#a6927c", "#a2543f"];
const AXIS_TICK = { fill: "#8a7663", fontSize: 10 };
const TOOLTIP_STYLE = {
  borderRadius: 10,
  border: "1px solid #e9dcc9",
  background: "#fffdf8",
  fontSize: 11,
  color: "#2e2723",
};

interface Point {
  label: string;
  [series: string]: string | number;
}

/** Build chart points from the result rows, using only columns the API named. */
function buildPoints(chart: ChartHint, result: QueryResult): Point[] {
  if (!chart.x_axis) return [];
  const xIndex = result.columns.indexOf(chart.x_axis);
  const series = chart.y_axis
    .map((name) => ({ name, index: result.columns.indexOf(name) }))
    .filter((entry) => entry.index >= 0);
  if (xIndex < 0 || series.length === 0) return [];

  return result.rows.map((row) => {
    const point: Point = {
      label: row[xIndex] === null ? "—" : String(row[xIndex]),
    };
    for (const entry of series) {
      point[entry.name] = Number(row[entry.index] ?? 0);
    }
    return point;
  });
}

export function ResultChart({ chart, result }: { chart: ChartHint; result: QueryResult }) {
  const points = buildPoints(chart, result);
  if (chart.type === "table" || points.length === 0) return null;

  const seriesNames = chart.y_axis.filter((name) => result.columns.includes(name));
  const compact = (value: number) =>
    new Intl.NumberFormat("en-US", { notation: "compact" }).format(value);

  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
          Visualization · {chart.type}
        </h3>
        <span className="text-[10px] text-taupe-500">
          {chart.x_axis} by {seriesNames.join(", ")}
        </span>
      </div>

      {chart.type === "pie" ? (
        <div className="flex flex-col items-center gap-3 sm:flex-row">
          <div
            className="h-52 w-52 shrink-0"
            role="img"
            aria-label={`Pie chart of ${seriesNames.join(", ")} by ${chart.x_axis}`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={points.map((point) => ({
                    name: point.label,
                    value: Number(point[seriesNames[0]] ?? 0),
                  }))}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={44}
                  outerRadius={78}
                  paddingAngle={2}
                  stroke="none"
                >
                  {points.map((point, index) => (
                    <Cell key={point.label} fill={COLOURS[index % COLOURS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  formatter={(value) => [formatNumber(Number(value)), seriesNames[0]]}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="w-full space-y-1.5">
            {points.map((point, index) => (
              <li key={point.label} className="flex items-center gap-2 text-[11px]">
                <span
                  className="size-2 shrink-0 rounded-full"
                  style={{ backgroundColor: COLOURS[index % COLOURS.length] }}
                  aria-hidden="true"
                />
                <span className="flex-1 truncate text-ink-700">{point.label}</span>
                <span className="tabular-nums text-taupe-600">
                  {formatNumber(Number(point[seriesNames[0]] ?? 0))}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div
          className="h-64 w-full"
          role="img"
          aria-label={`${chart.type} chart of ${seriesNames.join(", ")} by ${chart.x_axis}`}
        >
          <ResponsiveContainer width="100%" height="100%">
            {chart.type === "line" ? (
              <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#e9dcc9" vertical={false} />
                <XAxis dataKey="label" tick={AXIS_TICK} axisLine={false} tickLine={false} />
                <YAxis
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  width={52}
                  tickFormatter={compact}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                {seriesNames.map((name, index) => (
                  <Line
                    key={name}
                    type="monotone"
                    dataKey={name}
                    stroke={COLOURS[index % COLOURS.length]}
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                ))}
              </LineChart>
            ) : (
              <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#e9dcc9" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  interval={0}
                  angle={points.length > 6 ? -18 : 0}
                  height={points.length > 6 ? 52 : 30}
                  textAnchor={points.length > 6 ? "end" : "middle"}
                />
                <YAxis
                  tick={AXIS_TICK}
                  axisLine={false}
                  tickLine={false}
                  width={52}
                  tickFormatter={compact}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "#f3ebdd" }} />
                {seriesNames.map((name, index) => (
                  <Bar
                    key={name}
                    dataKey={name}
                    fill={COLOURS[index % COLOURS.length]}
                    radius={[3, 3, 0, 0]}
                  />
                ))}
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
