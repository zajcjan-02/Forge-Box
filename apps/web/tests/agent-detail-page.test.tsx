import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => ({
    id: "11111111-1111-1111-1111-111111111111",
    node_id: "22222222-2222-2222-2222-222222222222",
    node_name: "simulated-agent",
    name: "simulated-agent",
    version: "0.1.0",
    status: "online",
    last_seen_at: "2026-05-22T19:10:00Z",
    registered_at: "2026-05-22T19:00:00Z",
    created_at: "2026-05-22T19:00:00Z",
    updated_at: "2026-05-22T19:10:00Z",
  })),
  getDeployments: vi.fn(async () => [
    {
      id: "deployment-1",
      node_id: "22222222-2222-2222-2222-222222222222",
      agent_id: "11111111-1111-1111-1111-111111111111",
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
  getLatestRuntimeCapabilities: vi.fn(async () => ({
    job_id: "job-1",
    completed_at: "2026-05-23T10:01:00Z",
    capabilities: {
      docker_available: true,
      docker_version: "26.1.4",
      compose_available: true,
      compose_version: "2.29.1",
      runtime: "docker_compose",
      can_manage_forgebox_deployments: true,
    },
  })),
  getJobs: vi.fn(async () => [
    {
      id: "job-2",
      agent_id: "11111111-1111-1111-1111-111111111111",
      agent_name: "simulated-agent",
      node_id: "22222222-2222-2222-2222-222222222222",
      node_name: "simulated-agent",
      deployment_id: null,
      type: "runtime.capabilities.inspect",
      status: "succeeded",
      created_at: "2026-05-23T10:00:00Z",
      completed_at: "2026-05-23T10:01:00Z",
    },
  ]),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getLatestTargetHealth: vi.fn(async () => ({
    data: {
      id: "health-1",
      target_type: "agent",
      target_id: "11111111-1111-1111-1111-111111111111",
      status: "healthy",
      summary: "Agent loop active.",
      observed_at: "2026-05-23T10:06:00Z",
      created_at: "2026-05-23T10:06:00Z",
      source: "agent",
      metadata: { plain: "ok" },
    },
    error: null,
    status: 200,
  })),
  getIncidents: vi.fn(async () => ({
    data: [
      {
        id: "incident-1",
        rule_id: "rule-1",
        target_type: "agent",
        target_id: "11111111-1111-1111-1111-111111111111",
        severity: "warning",
        status: "open",
        title: "Agent stale: simulated-agent",
        summary: "Agent heartbeat is stale.",
        first_seen_at: "2026-05-23T10:02:00Z",
        last_seen_at: "2026-05-23T10:06:00Z",
        acknowledged_at: null,
        resolved_at: null,
        closed_at: null,
        created_at: "2026-05-23T10:02:00Z",
        updated_at: "2026-05-23T10:06:00Z",
        metadata: {},
      },
    ],
    error: null,
    status: 200,
  })),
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

import AgentDetailPage from "../app/agents/[id]/page";


describe("AgentDetailPage", () => {
  it("renders the agent detail page without secrets", async () => {
    const page = await AgentDetailPage({
      params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }),
    });

    render(page);

    expect(
      screen.getByRole("heading", { name: "simulated-agent" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Agent ID: 11111111-1111-1111-1111-111111111111"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("online").length).toBeGreaterThan(0);
    expect(screen.getByText("Version: 0.1.0")).toBeInTheDocument();
    expect(
      screen.getByRole("link", {
        name: "simulated-agent",
      }),
    ).toHaveAttribute("href", "/nodes/22222222-2222-2222-2222-222222222222");
    expect(screen.getByRole("link", { name: "Open activity" })).toHaveAttribute(
      "href",
      "/activity?actor_type=agent&actor_id=11111111-1111-1111-1111-111111111111",
    );
    expect(screen.getByText("Registered at: 2026-05-22T19:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("Last seen: 2026-05-22T19:10:00Z")).toBeInTheDocument();
    expect(screen.getByText("Docker available: true")).toBeInTheDocument();
    expect(screen.getByText("Docker version: 26.1.4")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Latest Health" })).toBeInTheDocument();
    expect(screen.getByText("Agent loop active.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related Incidents" })).toBeInTheDocument();
    expect(screen.getByText("Agent stale: simulated-agent")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Inspect runtime capabilities" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Smoke App Actions" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Deploy smoke app" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "List smoke deployments" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop smoke app" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove smoke app" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recent Jobs" })).toBeInTheDocument();
    expect(screen.getByText("runtime.capabilities.inspect")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "forgebox-smoke-app" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.queryByText("fb_agent_registered")).not.toBeInTheDocument();
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
  });
});
