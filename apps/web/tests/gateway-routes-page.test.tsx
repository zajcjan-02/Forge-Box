import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getGatewayRoutes: vi.fn(async () => [
    {
      id: "route-1",
      deployment_id: "deployment-1",
      node_id: "node-1",
      agent_id: "agent-1",
      route_slug: "whoami-demo",
      public_path: "/apps/whoami-demo",
      local_url: "http://localhost:8080/apps/whoami-demo",
      upstream_url: "http://host.docker.internal:18081",
      status: "active",
      metadata: {},
      created_at: "2026-05-26T10:00:00Z",
      updated_at: "2026-05-26T10:05:00Z",
      last_applied_at: "2026-05-26T10:05:00Z",
      disabled_at: null,
      removed_at: null,
    },
  ]),
  getGatewayHealth: vi.fn(async () => ({
    data: { reachable: true, status: "ok", detail: null },
    error: null,
    status: 200,
  })),
  getDeployments: vi.fn(async () => [
    {
      id: "deployment-1",
      node_id: "node-1",
      agent_id: "agent-1",
      name: "whoami-demo",
      runtime: "docker_compose",
      status: "running",
      runtime_deployment_id: "whoami-demo",
      working_directory: "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
      metadata: {},
      created_at: "2026-05-26T10:00:00Z",
      updated_at: "2026-05-26T10:05:00Z",
      last_seen_at: "2026-05-26T10:05:00Z",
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

import GatewayRoutesPage from "../app/gateway/routes/page";

describe("GatewayRoutesPage", () => {
  it("renders the page and route rows", async () => {
    const page = await GatewayRoutesPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Gateway" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Gateway Health" })).toBeInTheDocument();
    expect(screen.getAllByText("active").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.getByRole("link", { name: "http://localhost:8080/apps/whoami-demo" })).toHaveAttribute(
      "href",
      "http://localhost:8080/apps/whoami-demo",
    );
  });

  it("renders the empty state", async () => {
    const { getGatewayRoutes } = await import("../lib/api");
    vi.mocked(getGatewayRoutes).mockResolvedValueOnce([]);

    const page = await GatewayRoutesPage();

    render(page);

    expect(screen.getByText("No gateway routes yet.")).toBeInTheDocument();
  });
});
