import type { AuthUser } from "./auth-types";
import { buildLoginPath } from "./auth-navigation";

export const AUTH_TOKEN_COOKIE_NAME = "forgebox_access_token";
const ACCESS_TOKEN_STORAGE_KEY = "forgebox.auth.access_token";
const CURRENT_USER_STORAGE_KEY = "forgebox.auth.current_user";

let inMemoryAccessToken: string | null = null;

function hasWindow(): boolean {
  return typeof window !== "undefined";
}

function normalizeToken(token: string | null | undefined): string | null {
  const trimmedToken = token?.trim();
  return trimmedToken ? trimmedToken : null;
}

function writeAccessTokenCookie(token: string | null) {
  if (!hasWindow()) {
    return;
  }

  if (!token) {
    window.document.cookie = `${AUTH_TOKEN_COOKIE_NAME}=; Max-Age=0; Path=/; SameSite=Lax`;
    return;
  }

  window.document.cookie = `${AUTH_TOKEN_COOKIE_NAME}=${token}; Max-Age=${60 * 60 * 12}; Path=/; SameSite=Lax`;
}

export function getAccessToken(): string | null {
  if (inMemoryAccessToken) {
    return inMemoryAccessToken;
  }
  if (!hasWindow()) {
    return null;
  }

  const storedToken = normalizeToken(window.localStorage.getItem(ACCESS_TOKEN_STORAGE_KEY));
  inMemoryAccessToken = storedToken;
  return storedToken;
}

export function setAccessToken(token: string) {
  const normalizedToken = normalizeToken(token);
  if (!normalizedToken) {
    clearAccessToken();
    return;
  }

  inMemoryAccessToken = normalizedToken;

  if (hasWindow()) {
    window.localStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, normalizedToken);
  }
  writeAccessTokenCookie(normalizedToken);
}

export function clearAccessToken() {
  inMemoryAccessToken = null;

  if (hasWindow()) {
    window.localStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
  }
  writeAccessTokenCookie(null);
}

export function getStoredCurrentUser(): AuthUser | null {
  if (!hasWindow()) {
    return null;
  }

  const rawValue = window.localStorage.getItem(CURRENT_USER_STORAGE_KEY);
  if (!rawValue) {
    return null;
  }

  try {
    return JSON.parse(rawValue) as AuthUser;
  } catch {
    window.localStorage.removeItem(CURRENT_USER_STORAGE_KEY);
    return null;
  }
}

export function setStoredCurrentUser(user: AuthUser | null) {
  if (!hasWindow()) {
    return;
  }

  if (!user) {
    window.localStorage.removeItem(CURRENT_USER_STORAGE_KEY);
    return;
  }

  window.localStorage.setItem(CURRENT_USER_STORAGE_KEY, JSON.stringify(user));
}

export function clearStoredAuthState() {
  clearAccessToken();
  setStoredCurrentUser(null);
}

export function redirectToLogin(reason = "session-expired") {
  if (!hasWindow()) {
    return;
  }

  const nextPath = `${window.location.pathname}${window.location.search}`;
  try {
    window.location.assign(buildLoginPath(reason, nextPath));
  } catch {
    // jsdom does not implement full navigation during tests.
  }
}

export function handleUnauthorizedSession(reason = "session-expired") {
  clearStoredAuthState();
  redirectToLogin(reason);
}
