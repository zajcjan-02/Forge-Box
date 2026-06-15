import { render, screen } from "@testing-library/react";
import { waitFor } from "@testing-library/react";
import { vi } from "vitest";

const {
  getCurrentUser,
  logout,
  pathnameMock,
  replace,
  refresh,
} = vi.hoisted(() => ({
  getCurrentUser: vi.fn(),
  logout: vi.fn(),
  pathnameMock: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameMock(),
  useRouter: () => ({
    replace,
    refresh,
  }),
}));

vi.mock("../lib/auth-client", () => ({
  getCurrentUser,
  logout,
}));

vi.mock("../lib/auth-session", () => ({
  getAccessToken: () => "token-123",
  getStoredCurrentUser: () => ({
    id: "user-1",
    email: "operator@example.com",
    name: "Operator One",
    role: "operator",
  }),
}));

import { AppShell } from "../components/layout/AppShell";

describe("AppShell", () => {
  beforeEach(() => {
    pathnameMock.mockReset();
    getCurrentUser.mockReset();
    logout.mockReset();
    replace.mockReset();
    refresh.mockReset();
    pathnameMock.mockReturnValue("/");
    getCurrentUser.mockResolvedValue({
      id: "user-1",
      email: "operator@example.com",
      name: "Operator One",
      role: "operator",
    });
    logout.mockResolvedValue({ data: { status: "ok" }, error: null, status: 200 });
  });

  it("renders navigation and the current authenticated user without showing token values", async () => {
    render(
      <AppShell>
        <div>Test content</div>
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Health" })).toHaveAttribute("href", "/health");
    expect(screen.getByRole("link", { name: "Incidents" })).toHaveAttribute("href", "/incidents");
    expect(screen.getByRole("link", { name: "Alert Rules" })).toHaveAttribute("href", "/alert-rules");
    expect(screen.getByRole("link", { name: "App Templates" })).toHaveAttribute("href", "/app-templates");
    expect(screen.getByRole("link", { name: "Secrets" })).toHaveAttribute("href", "/secrets");
    expect(screen.getByRole("link", { name: "Nodes" })).toHaveAttribute("href", "/nodes");
    expect(screen.getByRole("link", { name: "Agents" })).toHaveAttribute("href", "/agents");
    expect(screen.getByRole("link", { name: "Jobs" })).toHaveAttribute("href", "/jobs");
    expect(screen.getByRole("link", { name: "Deployments" })).toHaveAttribute(
      "href",
      "/deployments",
    );
    expect(screen.getByRole("link", { name: "Activity" })).toHaveAttribute("href", "/activity");
    expect(screen.getByRole("link", { name: "Backups" })).toHaveAttribute("href", "/backup-policies");
    expect(screen.getByRole("link", { name: "Restores" })).toHaveAttribute("href", "/restore-runs");
    expect(screen.getByRole("link", { name: "Gateway" })).toHaveAttribute("href", "/gateway/routes");
    expect(screen.getByText("Stage 16E")).toBeInTheDocument();
    expect(screen.getByText("Auth Required")).toBeInTheDocument();
    expect(screen.getByText("Test content")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Operator One")).toBeInTheDocument();
    });
    expect(screen.getByText("operator@example.com")).toBeInTheDocument();
    expect(screen.getByText("operator")).toBeInTheDocument();
    expect(screen.queryByText("token-123")).not.toBeInTheDocument();
  });

  it("does not render the shell chrome on the login route", () => {
    pathnameMock.mockReturnValue("/login");

    render(
      <AppShell>
        <div>Login content</div>
      </AppShell>,
    );

    expect(screen.getByText("Login content")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
  });
});
