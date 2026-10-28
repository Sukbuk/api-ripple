import { API_TOKEN_HEADER } from "@/brand";
export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly hint?: string;
  readonly detail?: unknown;

  constructor(
    status: number,
    message: string,
    opts?: { code?: string; hint?: string; detail?: unknown },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = opts?.code;
    this.hint = opts?.hint;
    this.detail = opts?.detail;
  }
}

let apiToken: string | null = null;

export function setApiToken(token: string | null): void {
  apiToken = token;
}

export function getApiToken(): string | null {
  return apiToken;
}

export async function initApiSession(): Promise<void> {
  try {
    const res = await fetch("/api/system/session");
    if (!res.ok) return;
    const data = (await res.json()) as { auth_disabled?: boolean; token?: string | null };
    if (data.auth_disabled) {
      setApiToken(null);
      return;
    }
    setApiToken(data.token ?? null);
  } catch {
    setApiToken(null);
  }
}

function authHeaders(init?: HeadersInit): Headers {
  const headers = new Headers(init);
  if (apiToken) {
    headers.set(API_TOKEN_HEADER, apiToken);
  }
  return headers;
}

async function parseApiError(res: Response, path: string): Promise<ApiError> {
  const text = await res.text();
  let body: { detail?: unknown } | null = null;
  try {
    body = JSON.parse(text) as { detail?: unknown };
  } catch {
    body = null;
  }
  const detail = body?.detail;
  if (typeof detail === "object" && detail !== null) {
    const d = detail as Record<string, unknown>;
    if (d.error === "job_active") {
      return new ApiError(res.status, "A job is already running", {
        code: "job_active",
        detail: d.job,
        hint: "Open Jobs to view progress or cancel the active run.",
      });
    }
    if (typeof d.message === "string") {
      return new ApiError(res.status, d.message, {
        code: typeof d.code === "string" ? d.code : undefined,
        hint: typeof d.hint === "string" ? d.hint : undefined,
        detail,
      });
    }
    return new ApiError(res.status, `Request failed (${res.status})`, { detail });
  }
  if (typeof detail === "string") {
    return new ApiError(res.status, detail, { detail });
  }
  return new ApiError(res.status, `${res.status} ${path}: ${text.slice(0, 200)}`);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: authHeaders(init?.headers),
  });
  if (!res.ok) {
    throw await parseApiError(res, path);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  const contentType = res.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export function postJson<T>(path: string, body: unknown = {}): Promise<T> {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function putJson<T>(path: string, body: unknown): Promise<T> {
  return api(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function patchJson<T>(path: string, body: unknown): Promise<T> {
  return api(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteJson<T>(path: string, params?: Record<string, string>): Promise<T> {
  const qs = params ? `?${new URLSearchParams(params).toString()}` : "";
  return api(`${path}${qs}`, { method: "DELETE" });
}

export function postEmpty<T>(path: string): Promise<T> {
  return api(path, { method: "POST" });
}
