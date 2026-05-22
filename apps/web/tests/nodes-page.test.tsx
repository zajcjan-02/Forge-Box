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
    },
  ]),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
}));

import NodesPage from "../app/nodes/page";


describe("NodesPage", () => {
  it("renders the local node list", async () => {
    const page = await NodesPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Nodes" })).toBeInTheDocument();
    expect(screen.getByText("local-control-plane")).toBeInTheDocument();
    expect(screen.getByText("Status: online")).toBeInTheDocument();
    expect(screen.getByText("Role: control-plane")).toBeInTheDocument();
    expect(screen.getByText("Runtime: docker-compose")).toBeInTheDocument();
    expect(screen.getByText("Local: yes")).toBeInTheDocument();
  });
});
