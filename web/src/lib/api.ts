// HTTP client for the Dashlight API. In production the UI is served by the same
// Python server, so requests are same-origin. Under `next dev` (port 3000) they
// go to the API server on 127.0.0.1:8765 instead.

export function apiBase(): string {
  if (typeof window === "undefined") return "";
  if (process.env.NEXT_PUBLIC_API_BASE) return process.env.NEXT_PUBLIC_API_BASE;
  return window.location.port === "3000" ? "http://127.0.0.1:8765" : "";
}

export function wsUrl(): string {
  const base = apiBase() || window.location.origin;
  return base.replace(/^http/, "ws") + "/api/ws";
}

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiBase() + path, {
      method,
      headers: body !== undefined ? { "content-type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Can't reach the Dashlight server. Is `dashlight web` running?", 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    let code: string | undefined;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
      code = j.code;
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail, res.status, code);
  }
  return (await res.json()) as T;
}

export const api = {
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body: unknown = {}) => request<T>("POST", path, body),
  put: <T,>(path: string, body: unknown) => request<T>("PUT", path, body),
  del: <T,>(path: string) => request<T>("DELETE", path),
};

export const fetcher = <T,>(path: string) => api.get<T>(path);

export function downloadUrl(path: string): string {
  return apiBase() + path;
}
