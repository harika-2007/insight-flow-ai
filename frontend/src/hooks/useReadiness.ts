import { useCallback, useEffect, useState } from "react";

import { healthApi } from "../lib/api/endpoints";
import { ApiError } from "../lib/api/client";
import type { LivenessResponse, ReadinessResponse } from "../lib/api/types";

export interface PlatformStatus {
  identity: LivenessResponse | null;
  readiness: ReadinessResponse | null;
  error: ApiError | null;
  loading: boolean;
  refresh: () => Promise<void>;
}

interface StatusState {
  identity: LivenessResponse | null;
  readiness: ReadinessResponse | null;
  error: ApiError | null;
  loading: boolean;
}

/**
 * Reads real service state from the API.
 * No optimistic defaults: an unavailable backend is reported as unavailable.
 */
export function useReadiness(): PlatformStatus {
  const [state, setState] = useState<StatusState>({
    identity: null,
    readiness: null,
    error: null,
    loading: true,
  });

  const load = useCallback(async () => {
    setState((previous) => ({ ...previous, loading: true }));
    try {
      const [identity, readiness] = await Promise.all([healthApi.live(), healthApi.ready()]);
      setState({ identity, readiness, error: null, loading: false });
    } catch (cause) {
      const error =
        cause instanceof ApiError
          ? cause
          : new ApiError({ message: "Unexpected client error.", status: 0, code: "unknown" });
      setState({ identity: null, readiness: null, error, loading: false });
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return { ...state, refresh: load };
}
