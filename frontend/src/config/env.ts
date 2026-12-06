/**
 * Runtime configuration.
 *
 * In development VITE_API_BASE_URL is empty and the Vite dev server proxies
 * /api to FastAPI on 127.0.0.1:8000. Absolute origins are only used for
 * deployed environments.
 */
const rawBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "";

export const env = {
  apiBaseUrl: rawBaseUrl.replace(/\/+$/, ""),
  apiPrefix: "/api",
} as const;

export function apiUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${env.apiBaseUrl}${env.apiPrefix}${normalized}`;
}
