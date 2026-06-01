import { render, screen } from "@testing-library/react";

import { AppShell } from "../components/layout/AppShell";

describe("AppShell", () => {
  it("renders the primary navigation links", () => {
    render(
      <AppShell>
        <div>Test content</div>
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "App Templates" })).toHaveAttribute("href", "/app-templates");
    expect(screen.getByRole("link", { name: "Nodes" })).toHaveAttribute("href", "/nodes");
    expect(screen.getByRole("link", { name: "Agents" })).toHaveAttribute("href", "/agents");
    expect(screen.getByRole("link", { name: "Jobs" })).toHaveAttribute("href", "/jobs");
    expect(screen.getByRole("link", { name: "Deployments" })).toHaveAttribute(
      "href",
      "/deployments",
    );
    expect(screen.getByRole("link", { name: "Backups" })).toHaveAttribute("href", "/backup-policies");
    expect(screen.getByRole("link", { name: "Restores" })).toHaveAttribute("href", "/restore-runs");
    expect(screen.getByRole("link", { name: "Gateway" })).toHaveAttribute("href", "/gateway/routes");
    expect(screen.getByText("Stage 11")).toBeInTheDocument();
    expect(screen.getByText("Test content")).toBeInTheDocument();
  });
});
