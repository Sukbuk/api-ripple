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

export interface ApiSession {
  authDisabled: boolean;
  authenticated: boolean;
}

/**
 * The server never sends the API token to the browser. When auth is on, the user signs in once
 * with the token printed by `apiripple serve` and the server sets an HttpOnly session cookie,
 * which fetch and EventSource send automatically (same origin).
 */
export async function initApiSession(): Promise<ApiSession> {
  try {
    const res = await fetch("/api/system/session");
    if (!res.ok) return { authDisabled: false, authenticated: false };
    const data = (await res.json()) as { auth_disabled?: boolean; authenticated?: boolean };
    return { authDisabled: !!data.auth_disabled, authenticated: !!data.authenticated };
  } catch {
    return { authDisabled: false, authenticated: false };
  }
}

/** Returns true when the token was accepted and the session cookie is set. */
export async function signIn(token: string): Promise<boolean> {
  const res = await fetch("/api/system/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: token.trim() }),
  });
  return res.ok;
}

function authHeaders(init?: HeadersInit): Headers {
  return new Headers(init);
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
