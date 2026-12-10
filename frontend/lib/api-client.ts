const TOKEN_KEY = "knowledgeos_token";
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export function clearToken() {
  setToken(null);
}

interface ApiFetchOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  params?: Record<string, string | number | boolean | undefined>;
}

export async function apiFetch<T>(path: string, init?: ApiFetchOptions): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (init?.formData) {
    body = init.formData;
  } else if (init?.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.body);
  }

  const queryString = init?.params
    ? `?${new URLSearchParams(Object.entries(init.params).filter(([, value]) => value !== undefined).map(([key, value]) => [key, String(value)]))}`
    : "";
  const response = await fetch(`${API_BASE}${path}${queryString}`, {
    method: init?.method ?? "GET",
    headers,
    body,
  });

  if (response.status === 401) {
    clearToken();
    if (typeof window !== "undefined" && window.location.pathname !== "/login") {
      window.location.href = "/login";
    }
    throw new ApiError("unauthorized", 401);
  }

  if (response.status === 204) return undefined as T;
  if (!response.ok) {
    let detail = `request failed with status ${response.status}`;
    try {
      const error_body = await response.json();
      if (error_body?.detail) detail = String(error_body.detail);
    } catch {
      // keep default detail
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}
