import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getAppTemplates: vi.fn(async () => [
    {
      id: "whoami",
      name: "Whoami",
      version: "1.0.0",
      description: "Small HTTP service for testing deployments.",
      runtime: "docker_compose",
      category: "testing",
      is_builtin: true,
      is_deployable: true,
    },
  ]),
  getAppTemplate: vi.fn(async () => null),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getRecentNodeMetrics: vi.fn(async () => []),
  getDeployments: vi.fn(async () => []),
  getDeployment: vi.fn(async () => null),
  getDeploymentEvents: vi.fn(async () => []),
  getDeploymentJobs: vi.fn(async () => []),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  getLatestRuntimeCapabilities: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
}));

import AppTemplatesPage from "../app/app-templates/page";

describe("AppTemplatesPage", () => {
  it("renders the app template catalog", async () => {
    const page = await AppTemplatesPage();

    render(page);

    expect(screen.getByRole("heading", { name: "App Templates" })).toBeInTheDocument();
    expect(screen.getByText("Whoami")).toBeInTheDocument();
    expect(screen.getByText("Small HTTP service for testing deployments.")).toBeInTheDocument();
    expect(screen.getByText("docker_compose")).toBeInTheDocument();
    expect(screen.getByText("testing")).toBeInTheDocument();
    expect(screen.getByText("1.0.0")).toBeInTheDocument();
    expect(screen.getByText("Deployable")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View template" })).toHaveAttribute(
      "href",
      "/app-templates/whoami",
    );
  });
});
