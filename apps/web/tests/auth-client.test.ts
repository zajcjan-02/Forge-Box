import { beforeEach, describe, expect, it, vi } from "vitest";

const { handleUnauthorizedSessionMock } = vi.hoisted(() => ({
  handleUnauthorizedSessionMock: vi.fn(),
}));

vi.mock("../lib/auth-session", async () => {
  const actual = await vi.importActual<typeof import("../lib/auth-session")>("../lib/auth-session");

  return {
    ...actual,
    handleUnauthorizedSession: vi.fn(() => {
      actual.clearStoredAuthState();
      handleUnauthorizedSessionMock();
    }),
  };
});

import {
  authenticatedFetch,
  getAccessToken,
  getAuthStatus,
  login,
  setAccessToken,
} from "../lib/auth-client";
import { clearStoredAuthState, getStoredCurrentUser, setStoredCurrentUser } from "../lib/auth-session";

describe("auth-client", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal("fetch", vi.fn());
    handleUnauthorizedSessionMock.mockReset();
    clearStoredAuthState();
    document.cookie = "forgebox_access_token=; Max-Age=0; Path=/; SameSite=Lax";
  });

  it("stores the access token and current user after login", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        access_token: "secret-token",
        token_type: "bearer",
        expires_at: "2026-06-02T12:00:00Z",
        user: {
          id: "user-1",
          email: "admin@example.com",
          name: "Admin User",
          role: "admin",
        },
      }),
    } as Response);

    const result = await login("admin@example.com", "bootstrap-password");

    expect(result.data?.access_token).toBe("secret-token");
    expect(getAccessToken()).toBe("secret-token");
    expect(getStoredCurrentUser()).toEqual({
      id: "user-1",
      email: "admin@example.com",
      name: "Admin User",
      role: "admin",
    });
    expect(document.cookie).toContain("forgebox_access_token=secret-token");
  });

  it("attaches the bearer token to authenticated requests", async () => {
    vi.mocked(fetch).mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    setAccessToken("secret-token");

    await authenticatedFetch("/api/jobs", { method: "GET" });

    const [, init] = vi.mocked(fetch).mock.calls[0] ?? [];
    const headers = new Headers((init as RequestInit | undefined)?.headers);
    expect(headers.get("Authorization")).toBe("Bearer secret-token");
  });

  it("clears the session and redirects to login on 401 responses", async () => {
    vi.mocked(fetch).mockResolvedValue(new Response(JSON.stringify({ error: "Unauthorized" }), { status: 401 }));
    setAccessToken("secret-token");
    setStoredCurrentUser({
      id: "user-1",
      email: "admin@example.com",
      name: "Admin User",
      role: "admin",
    });

    await authenticatedFetch("/api/jobs", { method: "GET" });

    expect(getAccessToken()).toBeNull();
    expect(getStoredCurrentUser()).toBeNull();
    expect(handleUnauthorizedSessionMock).toHaveBeenCalledTimes(1);
  });

  it("loads auth status without requiring a token", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        auth_enabled: true,
        has_users: true,
        bootstrap_required: false,
      }),
    } as Response);

    const result = await getAuthStatus();

    expect(result.data).toEqual({
      auth_enabled: true,
      has_users: true,
      bootstrap_required: false,
    });
    expect(fetch).toHaveBeenCalledWith("/api/auth/status", undefined);
  });
});
