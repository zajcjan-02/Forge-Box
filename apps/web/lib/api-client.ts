const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_INTERNAL_API_BASE_URL = "http://api:8000";

export type ApiRequestResult<T> = {
  data: T | null;
  error: string | null;
  status: number;
};

function getApiBaseUrl(): string {
  return (
    process.env.API_INTERNAL_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    DEFAULT_INTERNAL_API_BASE_URL ??
    DEFAULT_API_BASE_URL
  );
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

export async function requestJson<T>(path: string, init?: RequestInit): Promise<ApiRequestResult<T>> {
  const apiBaseUrl = getApiBaseUrl();

  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      cache: "no-store",
      ...init,
    });
    const payload = (await response.json().catch(() => null)) as T | Record<string, unknown> | null;

    if (!response.ok) {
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
