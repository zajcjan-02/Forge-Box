import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  fetchSystemInfo: async () => null,
}));

import HomePage from "../app/page";


describe("HomePage", () => {
  it("renders the dashboard overview cards", async () => {
    const page = await HomePage();

    render(page);

    expect(
      screen.getByRole("heading", {
        name: "ForgeBox",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /Operator control plane for health, incidents, alert rules, templates, secrets, nodes, agents, jobs, deployments, backups, restores, and gateway routes\./i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("App Templates")).toBeInTheDocument();
    expect(screen.getByText("Nodes")).toBeInTheDocument();
    expect(screen.getByText("Agents")).toBeInTheDocument();
    expect(screen.getByText("Jobs")).toBeInTheDocument();
    expect(screen.getByText("Deployments")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View app templates" })).toHaveAttribute(
      "href",
      "/app-templates",
    );
    expect(screen.getByRole("link", { name: "View nodes" })).toHaveAttribute("href", "/nodes");
    expect(screen.getByRole("link", { name: "View agents" })).toHaveAttribute("href", "/agents");
    expect(screen.getByRole("link", { name: "View jobs" })).toHaveAttribute("href", "/jobs");
    expect(screen.getByRole("link", { name: "View deployments" })).toHaveAttribute(
      "href",
      "/deployments",
    );
  });
});
