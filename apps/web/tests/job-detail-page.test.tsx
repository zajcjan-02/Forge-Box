import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => ({
    id: "job-1",
    agent_id: "11111111-1111-1111-1111-111111111111",
    agent_name: "simulated-agent",
    node_id: "22222222-2222-2222-2222-222222222222",
    node_name: "simulated-agent-node",
    deployment_id: "deployment-1",
    type: "runtime.capabilities.inspect",
    status: "failed",
    payload: { requested_by: "web", token_hash: "deadbeef" },
    result: {
      docker_available: true,
      docker_version: "26.1.4",
      agent_token: "fb_agent_registered",
    },
    error_message: "metrics collector unavailable",
    created_at: "2026-05-23T12:00:00Z",
    updated_at: "2026-05-23T12:00:02Z",
    dispatched_at: "2026-05-23T12:00:01Z",
    started_at: "2026-05-23T12:00:02Z",
    completed_at: "2026-05-23T12:00:03Z",
    cancelled_at: null,
  })),
  getJobLogs: vi.fn(async () => [
    {
      id: "log-1",
      job_id: "job-1",
      level: "info",
      message: "Job queued",
      created_at: "2026-05-23T12:00:00Z",
    },
    {
      id: "log-2",
      job_id: "job-1",
      level: "error",
      message: "metrics collector unavailable",
      created_at: "2026-05-23T12:00:03Z",
    },
  ]),
  getIncidents: vi.fn(async () => ({
    data: [
      {
        id: "incident-1",
        rule_id: "rule-1",
        target_type: "deployment",
        target_id: "deployment-1",
        severity: "error",
        status: "open",
        title: "Deployment not running: whoami-demo",
        summary: "Deployment health snapshot reports a non-running state.",
        first_seen_at: "2026-05-23T12:00:00Z",
        last_seen_at: "2026-05-23T12:00:03Z",
        acknowledged_at: null,
        resolved_at: null,
        closed_at: null,
        created_at: "2026-05-23T12:00:00Z",
        updated_at: "2026-05-23T12:00:03Z",
        metadata: {},
      },
    ],
    error: null,
    status: 200,
  })),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getRecentNodeMetrics: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import JobDetailPage from "../app/jobs/[id]/page";


describe("JobDetailPage", () => {
  it("renders job detail, logs, and safe fields only", async () => {
    const page = await JobDetailPage({
      params: Promise.resolve({ id: "job-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Job job-1" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open activity" })).toHaveAttribute(
      "href",
      "/activity?resource_type=job&resource_id=job-1",
    );
    expect(screen.getAllByText("failed").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "simulated-agent" })).toHaveAttribute(
      "href",
      "/agents/11111111-1111-1111-1111-111111111111",
    );
    expect(screen.getByRole("link", { name: "simulated-agent-node" })).toHaveAttribute(
      "href",
      "/nodes/22222222-2222-2222-2222-222222222222",
    );
    expect(screen.getByRole("link", { name: "deployment-1" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.getByText("Payload")).toBeInTheDocument();
    expect(screen.getByText("Result")).toBeInTheDocument();
    expect(screen.getByText("Error: metrics collector unavailable")).toBeInTheDocument();
    expect(screen.getByText("Logs")).toBeInTheDocument();
    expect(screen.getByText("Job queued")).toBeInTheDocument();
    expect(screen.getByText("metrics collector unavailable")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related Operational Incidents" })).toBeInTheDocument();
    expect(screen.getByText("Deployment not running: whoami-demo")).toBeInTheDocument();
    expect(screen.getAllByText(/redacted-key/i).length).toBeGreaterThan(0);
    expect(screen.queryByText("fb_agent_registered")).not.toBeInTheDocument();
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
  });
});
