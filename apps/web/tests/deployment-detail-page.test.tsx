import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getDeployment: vi.fn(),
  getDeploymentEvents: vi.fn(),
  getDeploymentJobs: vi.fn(),
  getGatewayRoutes: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getDeployment: apiMocks.getDeployment,
  getDeploymentEvents: apiMocks.getDeploymentEvents,
  getDeploymentJobs: apiMocks.getDeploymentJobs,
  getGatewayRoutes: apiMocks.getGatewayRoutes,
  getDeployments: vi.fn(async () => []),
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

vi.mock("../components/runtime-action-buttons", () => ({
  RuntimeActionButtons: ({ actions }: { actions: Array<{ label: string }> }) => (
    <div>
      {actions.map((action) => (
        <button key={action.label} type="button">
          {action.label}
        </button>
      ))}
    </div>
  ),
}));

import DeploymentDetailPage from "../app/deployments/[id]/page";

describe("DeploymentDetailPage", () => {
  beforeEach(() => {
    apiMocks.getDeployment.mockReset();
    apiMocks.getDeploymentEvents.mockReset();
    apiMocks.getDeploymentJobs.mockReset();
    apiMocks.getGatewayRoutes.mockReset();
  });

  it("renders overview, gateway routes, events, linked jobs, and lifecycle actions", async () => {
    apiMocks.getDeployment.mockResolvedValue({
      id: "deployment-1",
      node_id: "node-1",
      agent_id: "agent-1",
      name: "forgebox-smoke-app",
      runtime: "docker_compose",
      status: "running",
      runtime_deployment_id: "forgebox-smoke-app",
      working_directory: "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
      metadata: {
        last_runtime_result: {
          compose_file: "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app/docker-compose.yml",
          token_hash: "deadbeef",
        },
      },
      created_at: "2026-05-23T10:00:00Z",
      updated_at: "2026-05-23T10:05:00Z",
      last_seen_at: "2026-05-23T10:05:00Z",
      removed_at: null,
    });
    apiMocks.getDeploymentEvents.mockResolvedValue([
      {
        id: "event-1",
        deployment_id: "deployment-1",
        level: "info",
        event_type: "runtime_reported",
        message: "Runtime job runtime.compose.deploy_smoke_app succeeded",
        metadata: {},
        created_at: "2026-05-23T10:05:00Z",
      },
    ]);
    apiMocks.getDeploymentJobs.mockResolvedValue([
      {
        id: "job-1",
        agent_id: "agent-1",
        agent_name: "simulated-agent",
        node_id: "node-1",
        node_name: "simulated-node",
        deployment_id: "deployment-1",
        type: "runtime.compose.refresh_deployment",
        status: "succeeded",
        created_at: "2026-05-23T10:00:00Z",
        completed_at: "2026-05-23T10:05:00Z",
      },
    ]);
    apiMocks.getGatewayRoutes.mockResolvedValue([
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
        metadata: { token_hash: "deadbeef" },
        created_at: "2026-05-23T10:00:00Z",
        updated_at: "2026-05-23T10:05:00Z",
        last_applied_at: "2026-05-23T10:05:00Z",
        disabled_at: null,
        removed_at: null,
      },
    ]);

    const page = await DeploymentDetailPage({
      params: Promise.resolve({ id: "deployment-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "forgebox-smoke-app" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("Deployment ID: deployment-1")).toBeInTheDocument();
    expect(screen.getAllByText("running").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Runtime Metadata" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Gateway Routes" })).toBeInTheDocument();
    expect(screen.getByText("whoami-demo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "http://localhost:8080/apps/whoami-demo" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Linked Jobs" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "runtime.compose.refresh_deployment" })[0]).toHaveAttribute(
      "href",
      "/jobs/job-1",
    );
    expect(screen.getByRole("heading", { name: "Events" })).toBeInTheDocument();
    expect(screen.getByText("Event type: runtime_reported")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Actions" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh status" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restart" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Remove" }).length).toBeGreaterThan(0);
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
  });

  it("shows the removed deployment warning without start actions", async () => {
    apiMocks.getDeployment.mockResolvedValue({
      id: "deployment-2",
      node_id: "node-1",
      agent_id: "agent-1",
      name: "whoami-demo",
      runtime: "docker_compose",
      status: "removed",
      runtime_deployment_id: "whoami-demo",
      working_directory: "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
      metadata: {
        template_id: "whoami",
      },
      created_at: "2026-05-23T10:00:00Z",
      updated_at: "2026-05-23T10:10:00Z",
      last_seen_at: "2026-05-23T10:10:00Z",
      removed_at: "2026-05-23T10:10:00Z",
    });
    apiMocks.getDeploymentEvents.mockResolvedValue([]);
    apiMocks.getDeploymentJobs.mockResolvedValue([]);
    apiMocks.getGatewayRoutes.mockResolvedValue([]);

    const page = await DeploymentDetailPage({
      params: Promise.resolve({ id: "deployment-2" }),
    });

    render(page);

    expect(
      screen.getByText("Removed deployments cannot be started unless redeploy is implemented later."),
    ).toBeInTheDocument();
    expect(screen.getByText("No gateway route configured.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start" })).not.toBeInTheDocument();
    expect(screen.getByText("Template ID: whoami")).toBeInTheDocument();
  });
});
