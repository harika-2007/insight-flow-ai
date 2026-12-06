import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../lib/api/client";

export interface ResourceState<TData> {
  data: TData | null;
  error: ApiError | null;
  loading: boolean;
  refresh: () => void;
}

function asApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause;
  return new ApiError({
    message: "Unexpected client error while calling the API.",
    status: 0,
    code: "unknown",
  });
}

/**
 * Run one read request and expose explicit loading/error/success state.
 * A failed request clears the data: nothing stale is shown as current.
 */
export function useApiResource<TData>(loader: () => Promise<TData>): ResourceState<TData> {
  const [data, setData] = useState<TData | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const loaderRef = useRef(loader);

  useEffect(() => {
    loaderRef.current = loader;
  }, [loader]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    loaderRef
      .current()
      .then((result) => {
        if (!active) return;
        setData(result);
        setError(null);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setData(null);
        setError(asApiError(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  const refresh = useCallback(() => setAttempt((value) => value + 1), []);

  return { data, error, loading, refresh };
}
