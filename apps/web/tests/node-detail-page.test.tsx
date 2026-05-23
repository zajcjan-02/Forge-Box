import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => ({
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
  })),
  getLatestNodeMetrics: vi.fn(async () => ({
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
  })),
  getRecentNodeMetrics: vi.fn(async () => [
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
    {
      id: "33333333-3333-3333-3333-333333333333",
      node_id: "11111111-1111-1111-1111-111111111111",
      cpu_percent: 18,
      memory_total_bytes: 16000,
      memory_used_bytes: 8000,
      memory_percent: 50,
      disk_total_bytes: 100000,
      disk_used_bytes: 43000,
      disk_percent: 43,
      uptime_seconds: 19900,
      collected_at: "2026-05-22T13:00:00Z",
    },
  ]),
  fetchSystemInfo: vi.fn(async () => null),
}));

import * as api from "../lib/api";
import NodeDetailPage from "../app/nodes/[id]/page";


describe("NodeDetailPage", () => {
  it("renders node details and metrics", async () => {
    const page = await NodeDetailPage({
      params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }),
    });

    render(page);

    expect(
      screen.getByRole("heading", { name: "local-control-plane" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Hostname: forgebox-host")).toBeInTheDocument();
    expect(screen.getByText("online")).toBeInTheDocument();
    expect(screen.getByText("Role: control-plane")).toBeInTheDocument();
    expect(screen.getByText("Runtime: docker-compose")).toBeInTheDocument();
    expect(screen.getAllByText("CPU").length).toBeGreaterThan(0);
    expect(screen.getAllByText("31%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Memory").length).toBeGreaterThan(0);
    expect(screen.getAllByText("56.25%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Disk").length).toBeGreaterThan(0);
    expect(screen.getAllByText("44%").length).toBeGreaterThan(0);
    expect(screen.getByText("Uptime")).toBeInTheDocument();
    expect(screen.getByText("20000 seconds")).toBeInTheDocument();
    expect(screen.getByText("Last collected")).toBeInTheDocument();
    expect(screen.getAllByText("2026-05-22T13:05:00Z").length).toBeGreaterThan(0);
    expect(screen.getByRole("table", { name: "Recent Metrics" })).toBeInTheDocument();
    expect(screen.getByText("Collected At")).toBeInTheDocument();
  });

  it("renders a metrics fallback when no metrics exist", async () => {
    vi.mocked(api.getLatestNodeMetrics).mockResolvedValueOnce(null);
    vi.mocked(api.getRecentNodeMetrics).mockResolvedValueOnce([]);

    const page = await NodeDetailPage({
      params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }),
    });

    render(page);

    expect(screen.getByText("CPU")).toBeInTheDocument();
    expect(screen.getByText("Memory")).toBeInTheDocument();
    expect(screen.getByText("Disk")).toBeInTheDocument();
    expect(screen.getByText("Uptime")).toBeInTheDocument();
    expect(screen.getByText("Last collected")).toBeInTheDocument();
    expect(screen.getAllByText("No metrics collected yet.").length).toBeGreaterThan(0);
    expect(screen.queryByRole("table", { name: "Recent Metrics" })).not.toBeInTheDocument();
  });
});
