import type { ApiRequestResult } from "./api-client";
import {
  clearAccessToken,
  clearStoredAuthState,
  getAccessToken,
  getStoredCurrentUser,
  handleUnauthorizedSession,
  setAccessToken,
  setStoredCurrentUser,
} from "./auth-session";
import type {
  AuthLoginResponse,
  AuthLogoutResponse,
  AuthStatusResponse,
  AuthUser,
} from "./auth-types";

type JsonResponse<T> = {
  payload: T | null;
  response: Response;
};

function extractErrorMessage(payload: unknown, fallback: string, status?: number): string {
  if (payload && typeof payload === "object") {
    const candidate = payload as { detail?: unknown; error?: unknown };
    if (typeof candidate.detail === "string") {
      return candidate.detail;
    }
    if (typeof candidate.error === "string") {
      return candidate.error;
    }
  }

  if (status === 403) {
    return "You do not have permission to perform this action.";
  }

  return fallback;
}

async function parseJsonResponse<T>(response: Response): Promise<T | null> {
  return (await response.json().catch(() => null)) as T | null;
}

async function fetchJson<T>(
  input: RequestInfo | URL,
  init?: RequestInit,
  options?: {
    attachToken?: boolean;
    redirectOnUnauthorized?: boolean;
  },
): Promise<JsonResponse<T>> {
  const headers = new Headers(init?.headers);
  const token = options?.attachToken === false ? null : getAccessToken();
  let headersToSend: HeadersInit | undefined = init?.headers;

  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
    headersToSend = headers;
  }

  const response = await fetch(
    input,
    headersToSend === undefined
      ? init
      : {
          ...init,
          headers: headersToSend,
        },
  );

  if (response.status === 401 && options?.redirectOnUnauthorized !== false) {
    handleUnauthorizedSession();
  }

  return {
    payload: await parseJsonResponse<T>(response),
    response,
  };
}

export async function authenticatedFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  return (await fetchJson(input, init)).response;
}

export async function login(email: string, password: string): Promise<ApiRequestResult<AuthLoginResponse>> {
  try {
    const { payload, response } = await fetchJson<AuthLoginResponse & { error?: string }>(
      "/api/auth/login",
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ email, password }),
      },
      {
        attachToken: false,
        redirectOnUnauthorized: false,
      },
    );

    if (!response.ok || !payload) {
      return {
        data: null,
        error: extractErrorMessage(payload, "Invalid credentials.", response.status),
        status: response.status,
      };
    }

    setAccessToken(payload.access_token);
    setStoredCurrentUser(payload.user);

    return {
      data: payload,
      error: null,
      status: response.status,
    };
  } catch {
    return {
      data: null,
      error: "Login request failed.",
      status: 503,
    };
  }
}

export async function logout(): Promise<ApiRequestResult<AuthLogoutResponse>> {
  try {
    const { payload, response } = await fetchJson<AuthLogoutResponse & { error?: string }>(
      "/api/auth/logout",
      {
        method: "POST",
      },
      {
        redirectOnUnauthorized: false,
      },
    );

    clearStoredAuthState();

    if (!response.ok || !payload) {
      return {
        data: null,
        error: extractErrorMessage(payload, "Logout request failed.", response.status),
        status: response.status,
      };
    }

    return {
      data: payload,
      error: null,
      status: response.status,
    };
  } catch {
    clearStoredAuthState();
    return {
      data: null,
      error: "Logout request failed.",
      status: 503,
    };
  }
}

export async function getCurrentUser(): Promise<AuthUser | null> {
  try {
    const { payload, response } = await fetchJson<AuthUser & { error?: string }>("/api/auth/me");

    if (!response.ok || !payload) {
      if (response.status !== 401) {
        setStoredCurrentUser(null);
      }
      return null;
    }

    setStoredCurrentUser(payload);
    return payload;
  } catch {
    return getStoredCurrentUser();
  }
}

export async function getAuthStatus(): Promise<ApiRequestResult<AuthStatusResponse>> {
  try {
    const { payload, response } = await fetchJson<AuthStatusResponse & { error?: string }>(
      "/api/auth/status",
      undefined,
      {
        attachToken: false,
        redirectOnUnauthorized: false,
      },
    );

    if (!response.ok || !payload) {
      return {
        data: null,
        error: extractErrorMessage(payload, "Unable to load auth status.", response.status),
        status: response.status,
      };
    }

    return {
      data: payload,
      error: null,
      status: response.status,
    };
  } catch {
    return {
      data: null,
      error: "Unable to load auth status.",
      status: 503,
    };
  }
}

export { clearAccessToken, getAccessToken, setAccessToken };
export { extractErrorMessage as extractAuthErrorMessage, parseJsonResponse };
