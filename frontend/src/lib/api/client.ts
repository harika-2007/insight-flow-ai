import { apiUrl } from "../../config/env";
import type { ApiErrorBody } from "./types";

/** Error type every failed API call throws, carrying the server's error code. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(params: {
    message: string;
    status: number;
    code: string;
    requestId?: string;
    details?: unknown;
  }) {
    super(params.message);
    this.name = "ApiError";
    this.status = params.status;
    this.code = params.code;
    this.requestId = params.requestId;
    this.details = params.details;
  }
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null) return false;
  const candidate = (value as { error?: unknown }).error;
  return (
    typeof candidate === "object" &&
    candidate !== null &&
    typeof (candidate as { message?: unknown }).message === "string"
  );
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      headers: {
        Accept: "application/json",
        // Only JSON bodies get this header; FormData must keep the browser's
        // multipart boundary, which an explicit Content-Type would break.
        ...(typeof init.body === "string" ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
  } catch (cause) {
    throw new ApiError({
      message: "The API is unreachable. Is the backend running?",
      status: 0,
      code: "network_error",
      details: cause,
    });
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    if (isErrorBody(body)) {
      throw new ApiError({
        message: body.error.message,
        status: response.status,
        code: body.error.code,
        requestId: body.error.request_id,
        details: body.error.details,
      });
    }
    throw new ApiError({
      message: `Request failed with status ${response.status}.`,
      status: response.status,
      code: "http_error",
    });
  }

  return (await response.json()) as T;
}
