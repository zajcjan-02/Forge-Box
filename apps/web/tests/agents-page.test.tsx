import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getAgents: vi.fn(async () => [
    {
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
    },
  ]),
  getAgent: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
}));

import AgentsPage from "../app/agents/page";


describe("AgentsPage", () => {
  it("renders the agent list", async () => {
    const page = await AgentsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Agents" })).toBeInTheDocument();
    expect(screen.getByText("simulated-agent")).toBeInTheDocument();
    expect(screen.getByText("Status: online")).toBeInTheDocument();
    expect(screen.getByText("Version: 0.1.0")).toBeInTheDocument();
    expect(screen.getByText("Node: simulated-agent")).toBeInTheDocument();
    expect(screen.getByText("Last seen: 2026-05-22T19:10:00Z")).toBeInTheDocument();
  });
});
