import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getJobs: vi.fn(async () => [
    {
      id: "job-1",
      agent_id: "11111111-1111-1111-1111-111111111111",
      agent_name: "simulated-agent",
      node_id: "22222222-2222-2222-2222-222222222222",
      node_name: "simulated-agent-node",
      deployment_id: null,
      type: "agent.ping",
      status: "succeeded",
      created_at: "2026-05-23T12:00:00Z",
      completed_at: "2026-05-23T12:00:05Z",
    },
  ]),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getRecentNodeMetrics: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import JobsPage from "../app/jobs/page";


describe("JobsPage", () => {
  it("renders the jobs list with required fields", async () => {
    const page = await JobsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Jobs" })).toBeInTheDocument();
    expect(screen.getByText("agent.ping")).toBeInTheDocument();
    expect(screen.getByText("succeeded")).toBeInTheDocument();
    expect(screen.getByText("Agent: simulated-agent")).toBeInTheDocument();
    expect(screen.getByText("Node: simulated-agent-node")).toBeInTheDocument();
    expect(screen.getByText("Created at: 2026-05-23T12:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("Completed at: 2026-05-23T12:00:05Z")).toBeInTheDocument();
  });
});
