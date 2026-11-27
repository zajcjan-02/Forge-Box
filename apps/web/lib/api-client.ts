import { buildLoginPath } from "./auth-navigation";
import { AUTH_TOKEN_COOKIE_NAME, getAccessToken, handleUnauthorizedSession } from "./auth-session";

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_INTERNAL_API_BASE_URL = "http://api:8000";

export type ApiRequestResult<T> = {
  data: T | null;
  error: string | null;
  status: number;
};

export type ApiRequestInit = RequestInit & {
  authMode?: "auto" | "none";
  redirectOnUnauthorized?: boolean;
};

function getApiBaseUrl(): string {
  if (typeof window === "undefined") {
    return process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_INTERNAL_API_BASE_URL;
  }

  return process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL;
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const candidate = payload as { detail?: unknown; error?: unknown };
    if (typeof candidate.detail === "string") {
      return candidate.detail;
    }
    if (typeof candidate.error === "string") {
      return candidate.error;
    }
  }
  return fallback;
}

async function getServerAccessToken(): Promise<string | null> {
  try {
    const { cookies } = await import("next/headers");
    const cookieStore = await cookies();
    const token = cookieStore.get(AUTH_TOKEN_COOKIE_NAME)?.value?.trim();
    return token ? token : null;
  } catch {
    return null;
  }
}

async function getAuthorizationToken(authMode: "auto" | "none"): Promise<string | null> {
  if (authMode === "none") {
    return null;
  }

  if (typeof window !== "undefined") {
    return getAccessToken();
  }

  return getServerAccessToken();
}

async function redirectToLoginFromServer() {
  try {
    const { redirect } = await import("next/navigation");
    redirect(buildLoginPath("session-expired"));
  } catch {
    // Some server contexts (tests, proxy routes) do not support redirects.
  }
}

export async function requestJson<T>(path: string, init?: ApiRequestInit): Promise<ApiRequestResult<T>> {
  const apiBaseUrl = getApiBaseUrl();
  const authMode = init?.authMode ?? "auto";
  const redirectOnUnauthorized = init?.redirectOnUnauthorized ?? true;
  const token = await getAuthorizationToken(authMode);
  const headers = new Headers(init?.headers);

  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const requestInit: RequestInit = {
    ...init,
    headers,
  };

  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      cache: "no-store",
      ...requestInit,
    });
    const payload = (await response.json().catch(() => null)) as T | Record<string, unknown> | null;

    if (!response.ok) {
      if (response.status === 401 && token && authMode !== "none") {
        if (typeof window !== "undefined") {
          handleUnauthorizedSession();
        } else if (
          redirectOnUnauthorized &&
          (requestInit.method ?? "GET").toUpperCase() === "GET"
        ) {
          await redirectToLoginFromServer();
        }
      }

      return {
        data: null,
        error: extractErrorMessage(payload, `Request failed with status ${response.status}.`),
        status: response.status,
      };
    }

    return {
      data: payload as T,
      error: null,
      status: response.status,
    };
  } catch {
    return {
      data: null,
      error: "Backend request failed.",
      status: 503,
    };
  }
}

export async function fetchResource<T>(path: string): Promise<T | null> {
  return (await requestJson<T>(path)).data;
}

export async function fetchCollection<T>(path: string): Promise<T[]> {
  return (await requestJson<T[]>(path)).data ?? [];
}

export async function sendResource<T>(path: string, method: string): Promise<T | null> {
  return (await requestJson<T>(path, { method })).data;
}

export async function postJson<TResponse, TPayload>(
  path: string,
  payload: TPayload,
): Promise<TResponse | null> {
  return (await requestJson<TResponse>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  })).data;
}

export function buildQueryString(
  params: Record<string, string | number | undefined>,
): string {
  const searchParams = new URLSearchParams();

  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined) {
      searchParams.set(key, String(value));
    }
  });

  return searchParams.size > 0 ? `?${searchParams.toString()}` : "";
}
