import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getHealthSnapshots: vi.fn(),
  getIncidents: vi.fn(),
  getAgents: vi.fn(),
  getDeployments: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getHealthSnapshots: apiMocks.getHealthSnapshots,
  getIncidents: apiMocks.getIncidents,
  getAgents: apiMocks.getAgents,
  getDeployments: apiMocks.getDeployments,
}));

import HealthPage from "../app/health/page";

describe("HealthPage", () => {
  beforeEach(() => {
    apiMocks.getHealthSnapshots.mockReset();
    apiMocks.getIncidents.mockReset();
    apiMocks.getAgents.mockReset();
    apiMocks.getDeployments.mockReset();
  });

  it("renders health summary, incidents, stale agents, and unhealthy deployments", async () => {
    apiMocks.getHealthSnapshots.mockResolvedValue({
      data: [
        {
          id: "snapshot-agent",
          target_type: "agent",
          target_id: "agent-1",
          status: "healthy",
          summary: "Agent loop active.",
          observed_at: "2026-06-14T10:00:00Z",
          created_at: "2026-06-14T10:00:00Z",
          source: "agent",
          metadata: {},
        },
        {
          id: "snapshot-deployment",
          target_type: "deployment",
          target_id: "deployment-1",
          status: "unhealthy",
          summary: "Deployment runtime status is stopped.",
          observed_at: "2026-06-14T10:00:01Z",
          created_at: "2026-06-14T10:00:01Z",
          source: "agent",
          metadata: { runtime_status: "stopped" },
        },
      ],
      error: null,
      status: 200,
    });
    apiMocks.getIncidents.mockResolvedValue({
      data: [
        {
          id: "incident-1",
          rule_id: "rule-1",
          target_type: "deployment",
          target_id: "deployment-1",
          severity: "critical",
          status: "open",
          title: "Deployment not running: whoami-demo",
          summary: "Deployment health snapshot reports a non-running state.",
          first_seen_at: "2026-06-14T10:00:02Z",
          last_seen_at: "2026-06-14T10:00:03Z",
          acknowledged_at: null,
          resolved_at: null,
          closed_at: null,
          created_at: "2026-06-14T10:00:02Z",
          updated_at: "2026-06-14T10:00:03Z",
          metadata: {},
        },
      ],
      error: null,
      status: 200,
    });
    apiMocks.getAgents.mockResolvedValue([
      {
        id: "agent-1",
        node_id: "node-1",
        node_name: "worker-1",
        name: "worker-1",
        version: "0.1.0",
        status: "stale",
        last_seen_at: "2026-06-14T09:55:00Z",
        registered_at: "2026-06-14T09:00:00Z",
        created_at: "2026-06-14T09:00:00Z",
        updated_at: "2026-06-14T09:55:00Z",
      },
    ]);
    apiMocks.getDeployments.mockResolvedValue([
      {
        id: "deployment-1",
        node_id: "node-1",
        agent_id: "agent-1",
        name: "whoami-demo",
        runtime: "docker_compose",
        status: "stopped",
        runtime_deployment_id: "whoami-demo",
        working_directory: "/runtime/whoami-demo",
        metadata: {},
        created_at: "2026-06-14T09:30:00Z",
        updated_at: "2026-06-14T10:00:00Z",
        last_seen_at: "2026-06-14T10:00:00Z",
        removed_at: null,
      },
    ]);

    const page = await HealthPage();
    render(page);

    expect(screen.getByRole("heading", { name: "Health" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open incidents" })).toHaveAttribute("href", "/incidents");
    expect(screen.getByText("2 tracked targets")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Active Critical Incidents" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Deployment not running: whoami-demo" })).toHaveLength(2);
    expect(screen.getByRole("heading", { name: "Stale Agents" })).toBeInTheDocument();
    expect(screen.getByText("worker-1")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Unhealthy Deployments" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute("href", "/deployments/deployment-1");
  });

  it("renders unknown health statuses safely in the recent snapshot feed", async () => {
    apiMocks.getHealthSnapshots.mockResolvedValue({
      data: [
        {
          id: "snapshot-unknown",
          target_type: "agent",
          target_id: "agent-1",
          status: "mystery-health",
          summary: "Unknown status from backend.",
          observed_at: "2026-06-14T10:10:00Z",
          created_at: "2026-06-14T10:10:00Z",
          source: "agent",
          metadata: {},
        },
      ],
      error: null,
      status: 200,
    });
    apiMocks.getIncidents.mockResolvedValue({ data: [], error: null, status: 200 });
    apiMocks.getAgents.mockResolvedValue([]);
    apiMocks.getDeployments.mockResolvedValue([]);

    const page = await HealthPage();
    render(page);

    expect(screen.getByText("mystery-health")).toBeInTheDocument();
    expect(screen.getByText("Unknown status from backend.")).toBeInTheDocument();
  });

  it("shows readable error states without crashing", async () => {
    apiMocks.getHealthSnapshots.mockResolvedValue({ data: null, error: "Health API unavailable.", status: 503 });
    apiMocks.getIncidents.mockResolvedValue({ data: null, error: "Incident API unavailable.", status: 503 });
    apiMocks.getAgents.mockResolvedValue([]);
    apiMocks.getDeployments.mockResolvedValue([]);

    const page = await HealthPage();
    render(page);

    expect(screen.getByText("Health snapshots could not be loaded.")).toBeInTheDocument();
    expect(screen.getAllByText("Incident API unavailable.")).toHaveLength(2);
    expect(screen.getByText("No stale agents.")).toBeInTheDocument();
  });
});
