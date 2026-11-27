import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getNodes: vi.fn(async () => [
    {
      id: "11111111-1111-1111-1111-111111111111",
      name: "local-control-plane",
      hostname: "forgebox-host",
      role: "control-plane",
      status: "online",
      runtime: "docker-compose",
      is_local: true,
      os_name: "Linux",
      os_version: "1.0",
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
    },
    {
      id: "33333333-3333-3333-3333-333333333333",
      name: "simulated-agent",
      hostname: "simulated-agent",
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
      last_seen_at: "2026-05-22T13:05:00Z",
      created_at: "2026-05-22T12:05:00Z",
      updated_at: "2026-05-22T13:05:00Z",
      source: {
        source_type: "registered_agent",
        managed_by_agent: true,
        agent_id: "44444444-4444-4444-4444-444444444444",
        agent_name: "simulated-agent",
        agent_version: "0.1.0",
        agent_status: "online",
        agent_last_seen_at: "2026-05-22T13:05:00Z",
      },
      host_info_collected: false,
      metrics_collected: false,
    },
  ]),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
}));

import NodesPage from "../app/nodes/page";


describe("NodesPage", () => {
  it("renders local and remote nodes", async () => {
    const page = await NodesPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Nodes" })).toBeInTheDocument();
    expect(screen.getByText("local-control-plane")).toBeInTheDocument();
    expect(screen.getAllByText("online")).toHaveLength(2);
    expect(screen.getByText("Role: control-plane")).toBeInTheDocument();
    expect(screen.getByText("Runtime: docker-compose")).toBeInTheDocument();
    expect(screen.getByText("Local: yes")).toBeInTheDocument();
    expect(screen.getByText("simulated-agent")).toBeInTheDocument();
    expect(screen.getByText("Role: worker")).toBeInTheDocument();
    expect(screen.getByText("Runtime: unknown")).toBeInTheDocument();
    expect(screen.getByText("Local: no")).toBeInTheDocument();
  });
});
