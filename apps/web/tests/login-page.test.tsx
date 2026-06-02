import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const {
  cookiesMock,
  loginMock,
  redirectMock,
  replace,
  refresh,
} = vi.hoisted(() => ({
  cookiesMock: vi.fn(),
  loginMock: vi.fn(),
  redirectMock: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/headers", () => ({
  cookies: cookiesMock,
}));

vi.mock("next/navigation", () => ({
  redirect: redirectMock,
  useRouter: () => ({
    replace,
    refresh,
  }),
}));

vi.mock("../lib/auth-client", () => ({
  login: loginMock,
}));

import LoginPage from "../app/login/page";

describe("LoginPage", () => {
  beforeEach(() => {
    cookiesMock.mockReset();
    loginMock.mockReset();
    redirectMock.mockReset();
    replace.mockReset();
    refresh.mockReset();
    cookiesMock.mockResolvedValue({
      get: () => undefined,
    });
  });

  it("renders the login page with email and password fields", async () => {
    const page = await LoginPage({
      searchParams: Promise.resolve({
        reason: "auth-required",
      }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Sign in to ForgeBox" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    expect(screen.getByRole("status")).toHaveTextContent("Sign in to access ForgeBox.");
  });

  it("calls the auth helper and redirects to the requested page on success", async () => {
    loginMock.mockResolvedValue({
      data: {
        access_token: "secret-token",
        token_type: "bearer",
        expires_at: "2026-06-02T12:00:00Z",
        user: {
          id: "user-1",
          email: "admin@example.com",
          name: "Admin User",
          role: "admin",
        },
      },
      error: null,
      status: 200,
    });
    const user = userEvent.setup();
    const page = await LoginPage({
      searchParams: Promise.resolve({
        next: "/deployments",
      }),
    });

    render(page);

    await user.type(screen.getByLabelText("Email"), "admin@example.com");
    await user.type(screen.getByLabelText("Password"), "super-secret-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith("admin@example.com", "super-secret-password");
    });
    expect(replace).toHaveBeenCalledWith("/deployments");
    expect(refresh).toHaveBeenCalled();
    expect(document.body.textContent).not.toContain("secret-token");
  });

  it("shows a friendly invalid-credentials error", async () => {
    loginMock.mockResolvedValue({
      data: null,
      error: "Invalid credentials.",
      status: 401,
    });
    const user = userEvent.setup();
    const page = await LoginPage({
      searchParams: Promise.resolve({}),
    });

    render(page);

    await user.type(screen.getByLabelText("Email"), "admin@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials.");
    expect(replace).not.toHaveBeenCalled();
    expect(document.body.textContent).not.toContain("wrong-password");
  });
});
