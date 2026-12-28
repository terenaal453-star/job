export function getApiBase(): string {
  if (typeof window !== "undefined") {
    const injected = (window as unknown as { __JOBPILOT_API_BASE__?: string }).__JOBPILOT_API_BASE__;
    if (injected && injected.trim()) return injected.replace(/\/+$/, "");
  }
  const envBase = process.env.NEXT_PUBLIC_API_BASE;
  if (envBase && envBase.trim()) return envBase.replace(/\/+$/, "");
  return "/api/v1";
}

const API_BASE = "/api/v1";

function getCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit,
  timeoutMs: number
): Promise<Response> {
  if (!timeoutMs || timeoutMs <= 0) {
    return fetch(url, init);
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export async function ensureCsrf(timeoutMs = 20000): Promise<string> {
  let token = getCookie("csrftoken");
  if (!token) {
    try {
      const res = await fetchWithTimeout(
        `${getApiBase()}/auth/csrf/`,
        { credentials: "include" },
        timeoutMs
      );
      if (res.ok) {
        const contentType = res.headers.get("content-type") || "";
        if (contentType.includes("application/json")) {
          const data = await res.json();
          token = data.csrfToken || getCookie("csrftoken");
        }
      }
    } catch {
      // Surfacing connectivity error on the actual API request
    }
  }
  return token;
}

export class ApiError extends Error {
  status: number;
  data: unknown;
  code?: string;
  isNetworkError: boolean;

  constructor(
    message: string,
    status: number,
    data?: unknown,
    code?: string,
    isNetworkError = false
  ) {
    super(message);
    this.status = status;
    this.data = data;
    this.code = code;
    this.isNetworkError = isNetworkError;
  }
}

function extractErrorMessage(
  data: unknown,
  status: number,
  isJson: boolean
): { message: string; code?: string; isBackendDown: boolean } {
  const rawText = typeof data === "string" ? data : "";
  const isProxyRefused =
    !isJson &&
    (status === 502 ||
      status === 503 ||
      status === 504 ||
      (status === 500 &&
        (!rawText ||
          /ECONNREFUSED|Failed to proxy|connect ECONN/i.test(rawText) ||
          rawText.trim() === "Internal Server Error")));
  if (isProxyRefused) {
    return {
      message:
        "Cannot connect to the JobPilot backend server on http://127.0.0.1:8000. Please start the backend (./scripts/start.sh) and try again.",
      code: "backend_unreachable",
      isBackendDown: true,
    };
  }
  if (data && typeof data === "object") {
    const obj = data as Record<string, unknown>;
    const code = typeof obj.code === "string" ? obj.code : undefined;
    if (typeof obj.detail === "string" && obj.detail.trim()) {
      return { message: obj.detail, code, isBackendDown: false };
    }
    const messages: string[] = [];
    for (const [k, v] of Object.entries(obj)) {
      if (k === "code") continue;
      if (Array.isArray(v)) {
        messages.push(
          `${k === "non_field_errors" ? "" : `${k.replace(/_/g, " ")}: `}${v.join(" ")}`
        );
      } else if (typeof v === "string") {
        messages.push(
          `${k === "non_field_errors" ? "" : `${k.replace(/_/g, " ")}: `}${v}`
        );
      }
    }
    if (messages.length > 0) {
      return { message: messages.join(" • "), code, isBackendDown: false };
    }
  }
  return { message: `Request failed (${status})`, isBackendDown: false };
}

type UnauthorizedListener = () => void;
let unauthorizedListeners: UnauthorizedListener[] = [];

export function onUnauthorized(cb: UnauthorizedListener): () => void {
  unauthorizedListeners.push(cb);
  return () => {
    unauthorizedListeners = unauthorizedListeners.filter((fn) => fn !== cb);
  };
}

type BackendOnlineListener = () => void;
let backendOnlineListeners: BackendOnlineListener[] = [];

export function onBackendOnline(cb: BackendOnlineListener): () => void {
  backendOnlineListeners.push(cb);
  return () => {
    backendOnlineListeners = backendOnlineListeners.filter((fn) => fn !== cb);
  };
}

export interface ApiRequestOptions extends RequestInit {
  timeoutMs?: number;
}

export async function apiRequest<T = unknown>(
  path: string,
  options: ApiRequestOptions = {}
): Promise<T> {
  const { timeoutMs = 0, ...fetchOptions } = options;
  const method = (fetchOptions.method || "GET").toUpperCase();
  const headers = new Headers(fetchOptions.headers || {});
  const isFormData =
    typeof FormData !== "undefined" && fetchOptions.body instanceof FormData;

  if (!isFormData && !headers.has("Content-Type") && fetchOptions.body) {
    headers.set("Content-Type", "application/json");
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = await ensureCsrf(timeoutMs > 0 ? timeoutMs : 20000);
    if (csrf) headers.set("X-CSRFToken", csrf);
  }

  let res: Response;
  try {
    res = await fetchWithTimeout(
      `${getApiBase()}${path}`,
      {
        ...fetchOptions,
        method,
        headers,
        credentials: "include",
      },
      timeoutMs
    );
  } catch (err) {
    const isAbort = err instanceof Error && err.name === "AbortError";
    throw new ApiError(
      isAbort
        ? "The backend server took too long to respond. Please confirm Django is running on http://127.0.0.1:8000."
        : "Cannot reach the JobPilot backend server on http://127.0.0.1:8000. Please start the backend (./scripts/start.sh) and try again.",
      0,
      undefined,
      isAbort ? "timeout" : "network_error",
      true
    );
  }

  if (res.status === 204) {
    backendOnlineListeners.forEach((cb) => cb());
    return undefined as T;
  }

  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const data = isJson ? await res.json() : await res.text();

  if (!res.ok) {
    const isAuthEndpoint =
      path.startsWith("/auth/login") ||
      path.startsWith("/auth/register") ||
      path.startsWith("/auth/verify-email") ||
      path.startsWith("/auth/reset-password") ||
      path.startsWith("/auth/forgot-password") ||
      path.startsWith("/auth/me");
    if (res.status === 401 && !isAuthEndpoint) {
      unauthorizedListeners.forEach((cb) => cb());
    }
    const { message, code, isBackendDown } = extractErrorMessage(data, res.status, isJson);
    if (!isBackendDown) {
      backendOnlineListeners.forEach((cb) => cb());
    }
    throw new ApiError(message, res.status, data, code, isBackendDown);
  }

  backendOnlineListeners.forEach((cb) => cb());
  return data as T;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
