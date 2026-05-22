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
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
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
    expect(screen.getByText("Status: online")).toBeInTheDocument();
    expect(screen.getByText("Version: 0.1.0")).toBeInTheDocument();
    expect(
      screen.getByRole("link", {
        name: "simulated-agent",
      }),
    ).toHaveAttribute("href", "/nodes/22222222-2222-2222-2222-222222222222");
    expect(screen.getByText("Registered at: 2026-05-22T19:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("Last seen: 2026-05-22T19:10:00Z")).toBeInTheDocument();
    expect(screen.queryByText("fb_agent_registered")).not.toBeInTheDocument();
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
  });
});
