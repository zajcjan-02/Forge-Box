import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getDeployments: vi.fn(async () => [
    {
      id: "deployment-1",
      node_id: "node-1",
      agent_id: "agent-1",
      name: "forgebox-smoke-app",
      runtime: "docker_compose",
      status: "running",
      runtime_deployment_id: "forgebox-smoke-app",
      working_directory: "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
      metadata: {},
      created_at: "2026-05-23T10:00:00Z",
      updated_at: "2026-05-23T10:05:00Z",
      last_seen_at: "2026-05-23T10:05:00Z",
      removed_at: null,
    },
  ]),
  getDeployment: vi.fn(async () => null),
  getDeploymentEvents: vi.fn(async () => []),
  getDeploymentJobs: vi.fn(async () => []),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getLatestRuntimeCapabilities: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getRecentNodeMetrics: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import DeploymentsPage from "../app/deployments/page";

describe("DeploymentsPage", () => {
  it("renders deployment list fields", async () => {
    const page = await DeploymentsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Deployments" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "forgebox-smoke-app" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.getAllByText("running").length).toBeGreaterThan(0);
    expect(screen.getByText("docker_compose")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "agent-1" })).toHaveAttribute("href", "/agents/agent-1");
    expect(screen.getByRole("link", { name: "node-1" })).toHaveAttribute("href", "/nodes/node-1");
    expect(screen.getByText("2026-05-23T10:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("2026-05-23T10:05:00Z")).toBeInTheDocument();
  });

  it("renders the empty state", async () => {
    const { getDeployments } = await import("../lib/api");
    vi.mocked(getDeployments).mockResolvedValueOnce([]);

    const page = await DeploymentsPage();

    render(page);

    expect(screen.getByText("No deployments yet.")).toBeInTheDocument();
  });
});
