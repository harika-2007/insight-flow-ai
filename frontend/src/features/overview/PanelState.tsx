import type { ApiError } from "../../lib/api/client";

export function LoadingBlock({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2 py-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={index}
          className="h-3.5 animate-pulse rounded bg-beige-200/80"
          style={{ width: `${88 - index * 14}%` }}
        />
      ))}
    </div>
  );
}

export function EmptyBlock({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-lg border border-dashed border-beige-300 bg-ivory-50 px-4 py-6 text-center">
      <p className="text-xs font-semibold text-ink-700">{title}</p>
      <p className="mx-auto mt-1 max-w-sm text-[11px] leading-relaxed text-taupe-500">
        {detail}
      </p>
    </div>
  );
}

export function ErrorBlock({
  error,
  onRetry,
}: {
  error: ApiError;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-terracotta-500/25 bg-terracotta-100 px-4 py-3"
    >
      <p className="text-xs font-semibold text-terracotta-500">
        Could not load business data ({error.code})
      </p>
      <p className="mt-1 text-xs leading-relaxed text-taupe-600">{error.message}</p>
      {error.requestId ? (
        <p className="mt-2 font-mono text-[11px] text-taupe-500">
          request_id: {error.requestId}
        </p>
      ) : null}
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-2 text-[11px] font-semibold text-bronze-600 underline-offset-2 hover:underline"
        >
          Try again
        </button>
      ) : null}
    </div>
  );
}
