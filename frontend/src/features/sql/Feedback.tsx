import type { ApiError } from "../../lib/api/client";

/** Compact error block used by every SQL panel. */
export function SqlError({ error, title }: { error: ApiError; title: string }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-terracotta-500/25 bg-terracotta-100 px-3 py-2.5"
    >
      <p className="text-xs font-semibold text-terracotta-500">
        {title} ({error.code})
      </p>
      <p className="mt-1 text-[11px] leading-relaxed text-taupe-600">{error.message}</p>
      {error.requestId ? (
        <p className="mt-1.5 font-mono text-[10px] text-taupe-500">request_id: {error.requestId}</p>
      ) : null}
    </div>
  );
}

export function SqlSkeleton({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2 py-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={index}
          className="h-3 animate-pulse rounded bg-beige-200/80"
          style={{ width: `${86 - index * 16}%` }}
        />
      ))}
    </div>
  );
}

export function SqlEmpty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-lg border border-dashed border-beige-300 bg-ivory-50 px-3 py-5 text-center">
      <p className="text-[11px] font-semibold text-ink-700">{title}</p>
      <p className="mt-1 text-[11px] leading-relaxed text-taupe-500">{detail}</p>
    </div>
  );
}
