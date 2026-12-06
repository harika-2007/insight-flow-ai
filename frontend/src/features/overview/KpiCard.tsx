import { Card, CardBody } from "../../components/ui/Card";

export function KpiCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <Card className="h-full">
      <CardBody className="space-y-1">
        <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-taupe-500">
          {label}
        </p>
        <p className="text-2xl font-semibold tracking-tight text-ink-900 tabular-nums">
          {value}
        </p>
        <p className="text-[11px] leading-relaxed text-taupe-500">{hint}</p>
      </CardBody>
    </Card>
  );
}

export function KpiSkeleton() {
  return (
    <Card className="h-full">
      <CardBody className="space-y-2" aria-hidden="true">
        <div className="h-3 w-24 animate-pulse rounded bg-beige-200/80" />
        <div className="h-7 w-32 animate-pulse rounded bg-beige-200/80" />
        <div className="h-3 w-28 animate-pulse rounded bg-beige-200/60" />
      </CardBody>
    </Card>
  );
}
