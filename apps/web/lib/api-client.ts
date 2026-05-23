const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_INTERNAL_API_BASE_URL = "http://api:8000";

function getApiBaseUrl(): string {
  return (
    process.env.API_INTERNAL_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    DEFAULT_INTERNAL_API_BASE_URL ??
    DEFAULT_API_BASE_URL
  );
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T | null> {
  const apiBaseUrl = getApiBaseUrl();

  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      cache: "no-store",
      ...init,
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as T;
  } catch {
    return null;
  }
}

export async function fetchResource<T>(path: string): Promise<T | null> {
  return fetchJson<T>(path);
}

export async function fetchCollection<T>(path: string): Promise<T[]> {
  return (await fetchJson<T[]>(path)) ?? [];
}

export async function sendResource<T>(path: string, method: string): Promise<T | null> {
  return fetchJson<T>(path, { method });
}

export async function postJson<TResponse, TPayload>(
  path: string,
  payload: TPayload,
): Promise<TResponse | null> {
  return fetchJson<TResponse>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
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
