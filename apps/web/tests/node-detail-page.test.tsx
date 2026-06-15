import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getNode: vi.fn(),
  getNodeHostInfo: vi.fn(),
  getLatestNodeMetrics: vi.fn(),
  getRecentNodeMetrics: vi.fn(),
  getLatestTargetHealth: vi.fn(),
  getIncidents: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getNodes: vi.fn(async () => []),
  getNode: apiMocks.getNode,
  getNodeHostInfo: apiMocks.getNodeHostInfo,
  getLatestNodeMetrics: apiMocks.getLatestNodeMetrics,
  getRecentNodeMetrics: apiMocks.getRecentNodeMetrics,
  getLatestTargetHealth: apiMocks.getLatestTargetHealth,
  getIncidents: apiMocks.getIncidents,
  fetchSystemInfo: vi.fn(async () => null),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

import NodeDetailPage from "../app/nodes/[id]/page";

describe("NodeDetailPage", () => {
  it("renders the Stage 8 sections and labels host fields accurately", async () => {
    apiMocks.getNode.mockResolvedValueOnce({
      id: "11111111-1111-1111-1111-111111111111",
      name: "local-control-plane",
      hostname: "282c3ae53057",
      role: "control-plane",
      status: "online",
      runtime: "docker-compose",
      is_local: true,
      os_name: "Linux",
      os_version: "Debian GNU/Linux 12",
      architecture: "x86_64",
      cpu_model: "Test CPU",
      cpu_cores: 8,
      memory_total_bytes: 16000,
      last_seen_at: "2026-05-22T13:00:00Z",
      created_at: "2026-05-22T12:00:00Z",
      updated_at: "2026-05-22T13:00:00Z",
      source: {
        source_type: "local_control_plane",
        managed_by_agent: false,
        agent_id: null,
        agent_name: null,
        agent_version: null,
        agent_status: "unknown",
        agent_last_seen_at: null,
      },
      host_info_collected: true,
      metrics_collected: true,
    });
    apiMocks.getNodeHostInfo.mockResolvedValueOnce({
      id: "host-info-1",
      node_id: "11111111-1111-1111-1111-111111111111",
      host_display_name: "local-control-plane-host",
      environment_hostname: "282c3ae53057",
      container_hostname: "282c3ae53057",
      os_name: "Linux",
      os_version: "Debian GNU/Linux 12",
      kernel_version: "6.8.0",
      architecture: "x86_64",
      machine: "x86_64",
      cpu_model: "Test CPU",
      cpu_physical_cores: 4,
      cpu_logical_cores: 8,
      memory_total_bytes: 16_000,
      environment_type: "container",
      is_containerized: true,
      runtime: "docker-compose",
      docker_available: false,
      docker_version: null,
      compose_available: false,
      compose_version: null,
      can_manage_forgebox_deployments: false,
      metadata: {},
      collected_at: "2026-05-22T13:05:00Z",
    });
    apiMocks.getLatestNodeMetrics.mockResolvedValueOnce({
      id: "22222222-2222-2222-2222-222222222222",
      node_id: "11111111-1111-1111-1111-111111111111",
      cpu_percent: 31,
      memory_total_bytes: 16000,
      memory_used_bytes: 9000,
      memory_percent: 56.25,
      disk_total_bytes: 100000,
      disk_used_bytes: 44000,
      disk_percent: 44,
      uptime_seconds: 20000,
      collected_at: "2026-05-22T13:05:00Z",
    });
    apiMocks.getRecentNodeMetrics.mockResolvedValueOnce([
      {
        id: "22222222-2222-2222-2222-222222222222",
        node_id: "11111111-1111-1111-1111-111111111111",
        cpu_percent: 31,
        memory_total_bytes: 16000,
        memory_used_bytes: 9000,
        memory_percent: 56.25,
        disk_total_bytes: 100000,
        disk_used_bytes: 44000,
        disk_percent: 44,
        uptime_seconds: 20000,
        collected_at: "2026-05-22T13:05:00Z",
      },
    ]);
    apiMocks.getLatestTargetHealth.mockResolvedValueOnce({
      data: {
        id: "health-1",
        target_type: "node",
        target_id: "11111111-1111-1111-1111-111111111111",
        status: "healthy",
        summary: "Node metrics are within thresholds.",
        observed_at: "2026-05-22T13:06:00Z",
        created_at: "2026-05-22T13:06:00Z",
        source: "system",
        metadata: {},
      },
      error: null,
      status: 200,
    });
    apiMocks.getIncidents.mockResolvedValueOnce({ data: [], error: null, status: 200 });

    const page = await NodeDetailPage({
      params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Host / Environment" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Runtime Capabilities" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Latest Metrics" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recent Metrics" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Linked Agent / Source" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Latest Health" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related Incidents" })).toBeInTheDocument();
    expect(screen.getByText("Environment hostname")).toBeInTheDocument();
    expect(screen.getByText("Container hostname")).toBeInTheDocument();
    expect(screen.queryByText(/^Hostname:/)).not.toBeInTheDocument();
    expect(screen.getByText("local-control-plane-host")).toBeInTheDocument();
    expect(
      screen.getByText(
        "This node is running inside a container. The environment hostname may be the container hostname, not the physical host.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Source: Local control plane")).toBeInTheDocument();
    expect(screen.getByText("Managed by agent: No")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh local host info" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh local metrics" })).toBeInTheDocument();
    expect(screen.getAllByText("31%").length).toBeGreaterThan(0);
    expect(screen.getByRole("table", { name: "Recent Metrics" })).toBeInTheDocument();
  });

  it("renders stale remote agent details and hides local refresh actions", async () => {
    apiMocks.getNode.mockResolvedValueOnce({
      id: "33333333-3333-3333-3333-333333333333",
      name: "simulated-agent-node",
      hostname: "agent-container",
      role: "worker",
      status: "online",
      runtime: "unknown",
      is_local: false,
      os_name: "Linux",
      os_version: "6.x",
      architecture: "x86_64",
      cpu_model: null,
      cpu_cores: null,
      memory_total_bytes: null,
      last_seen_at: "2026-05-22T13:00:00Z",
      created_at: "2026-05-22T12:00:00Z",
      updated_at: "2026-05-22T13:00:00Z",
      source: {
        source_type: "registered_agent",
        managed_by_agent: true,
        agent_id: "44444444-4444-4444-4444-444444444444",
        agent_name: "simulated-agent",
        agent_version: "0.1.0",
        agent_status: "stale",
        agent_last_seen_at: "2026-05-22T12:50:00Z",
      },
      host_info_collected: true,
      metrics_collected: false,
    });
    apiMocks.getNodeHostInfo.mockResolvedValueOnce({
      id: "host-info-2",
      node_id: "33333333-3333-3333-3333-333333333333",
      host_display_name: null,
      environment_hostname: "agent-container",
      container_hostname: null,
      os_name: "Linux",
      os_version: "Debian GNU/Linux 12",
      kernel_version: "6.8.0",
      architecture: "x86_64",
      machine: "x86_64",
      cpu_model: "Test CPU",
      cpu_physical_cores: 4,
      cpu_logical_cores: 8,
      memory_total_bytes: 16_000,
      environment_type: "unknown",
      is_containerized: false,
      runtime: "unknown",
      docker_available: null,
      docker_version: null,
      compose_available: null,
      compose_version: null,
      can_manage_forgebox_deployments: null,
      metadata: {},
      collected_at: "2026-05-22T13:05:00Z",
    });
    apiMocks.getLatestNodeMetrics.mockResolvedValueOnce(null);
    apiMocks.getRecentNodeMetrics.mockResolvedValueOnce([]);
    apiMocks.getLatestTargetHealth.mockResolvedValueOnce({ data: null, error: null, status: 200 });
    apiMocks.getIncidents.mockResolvedValueOnce({ data: [], error: null, status: 200 });

    const page = await NodeDetailPage({
      params: Promise.resolve({ id: "33333333-3333-3333-3333-333333333333" }),
    });

    render(page);

    expect(screen.getByText("Source")).toBeInTheDocument();
    expect(screen.getByText("Registered agent")).toBeInTheDocument();
    expect(screen.getByText("Not configured")).toBeInTheDocument();
    expect(screen.getByText("stale")).toBeInTheDocument();
    expect(screen.getByText("simulated-agent")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText("No metrics collected yet.")).toBeInTheDocument();
    expect(screen.getByText("Use the agent.collect_metrics_once job to request immediate metrics.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Refresh local host info" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Refresh local metrics" })).not.toBeInTheDocument();
    expect(
      screen.queryByText(
        "This node is running inside a container. The environment hostname may be the container hostname, not the physical host.",
      ),
    ).not.toBeInTheDocument();
  });

  it("renders clear fallback states when host info and source data are missing", async () => {
    apiMocks.getNode.mockResolvedValueOnce({
      id: "55555555-5555-5555-5555-555555555555",
      name: "mystery-node",
      hostname: null,
      role: "worker",
      status: "unknown",
      runtime: null,
      is_local: false,
      os_name: null,
      os_version: null,
      architecture: null,
      cpu_model: null,
      cpu_cores: null,
      memory_total_bytes: null,
      last_seen_at: null,
      created_at: "2026-05-22T12:00:00Z",
      updated_at: "2026-05-22T13:00:00Z",
      source: {
        source_type: "unknown",
        managed_by_agent: false,
        agent_id: null,
        agent_name: null,
        agent_version: null,
        agent_status: "unknown",
        agent_last_seen_at: null,
      },
      host_info_collected: false,
      metrics_collected: false,
    });
    apiMocks.getNodeHostInfo.mockResolvedValueOnce(null);
    apiMocks.getLatestNodeMetrics.mockResolvedValueOnce(null);
    apiMocks.getRecentNodeMetrics.mockResolvedValueOnce([]);
    apiMocks.getLatestTargetHealth.mockResolvedValueOnce({ data: null, error: null, status: 200 });
    apiMocks.getIncidents.mockResolvedValueOnce({ data: [], error: null, status: 200 });

    const page = await NodeDetailPage({
      params: Promise.resolve({ id: "55555555-5555-5555-5555-555555555555" }),
    });

    render(page);

    expect(screen.getByText("Host info not collected yet.")).toBeInTheDocument();
    expect(screen.getByText("No linked agent found.")).toBeInTheDocument();
    expect(screen.getByText("Source: Unknown")).toBeInTheDocument();
    expect(screen.getByText("Recent metric history will appear once snapshots are submitted.")).toBeInTheDocument();
  });
});
