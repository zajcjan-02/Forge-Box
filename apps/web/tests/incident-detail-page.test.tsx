import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getIncident: vi.fn(),
  getIncidentEvents: vi.fn(),
  getLatestTargetHealth: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getIncident: apiMocks.getIncident,
  getIncidentEvents: apiMocks.getIncidentEvents,
  getLatestTargetHealth: apiMocks.getLatestTargetHealth,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

import IncidentDetailPage from "../app/incidents/[id]/page";

describe("IncidentDetailPage", () => {
  beforeEach(() => {
    apiMocks.getIncident.mockReset();
    apiMocks.getIncidentEvents.mockReset();
    apiMocks.getLatestTargetHealth.mockReset();
  });

  it("renders incident events, redacted metadata, and only valid open actions", async () => {
    apiMocks.getIncident.mockResolvedValue({
      data: {
        id: "incident-1",
        rule_id: "rule-1",
        target_type: "deployment",
        target_id: "deployment-1",
        severity: "critical",
        status: "open",
        title: "Deployment not running: whoami-demo",
        summary: "Deployment health snapshot reports a non-running state.",
        first_seen_at: "2026-06-14T10:00:00Z",
        last_seen_at: "2026-06-14T10:01:00Z",
        acknowledged_at: null,
        resolved_at: null,
        closed_at: null,
        created_at: "2026-06-14T10:00:00Z",
        updated_at: "2026-06-14T10:01:00Z",
        metadata: {
          join_token: "fb_join_secret",
        },
      },
      error: null,
      status: 200,
    });
    apiMocks.getIncidentEvents.mockResolvedValue({
      data: [
        {
          id: "event-1",
          incident_id: "incident-1",
          event_type: "created",
          level: "warning",
          message: "Deployment health degraded.",
          actor_type: "system",
          actor_id: null,
          created_at: "2026-06-14T10:00:00Z",
          metadata: {
            agent_token: "fb_agent_secret",
          },
        },
      ],
      error: null,
      status: 200,
    });
    apiMocks.getLatestTargetHealth.mockResolvedValue({
      data: {
        id: "health-1",
        target_type: "deployment",
        target_id: "deployment-1",
        status: "unhealthy",
        summary: "Deployment runtime status is stopped.",
        observed_at: "2026-06-14T10:00:00Z",
        created_at: "2026-06-14T10:00:00Z",
        source: "agent",
        metadata: {},
      },
      error: null,
      status: 200,
    });

    const page = await IncidentDetailPage({
      params: Promise.resolve({ id: "incident-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Deployment not running: whoami-demo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acknowledge" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resolve" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
    expect(screen.getByText("Deployment health degraded.")).toBeInTheDocument();
    expect(screen.queryByText("fb_join_secret")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
  });

  it("only shows the close action for resolved incidents", async () => {
    apiMocks.getIncident.mockResolvedValue({
      data: {
        id: "incident-2",
        rule_id: "rule-2",
        target_type: "agent",
        target_id: "agent-1",
        severity: "warning",
        status: "resolved",
        title: "Agent stale: worker-1",
        summary: "Agent heartbeat exceeded the stale threshold.",
        first_seen_at: "2026-06-14T09:50:00Z",
        last_seen_at: "2026-06-14T10:05:00Z",
        acknowledged_at: "2026-06-14T09:55:00Z",
        resolved_at: "2026-06-14T10:05:00Z",
        closed_at: null,
        created_at: "2026-06-14T09:50:00Z",
        updated_at: "2026-06-14T10:05:00Z",
        metadata: {},
      },
      error: null,
      status: 200,
    });
    apiMocks.getIncidentEvents.mockResolvedValue({ data: [], error: null, status: 200 });
    apiMocks.getLatestTargetHealth.mockResolvedValue({ data: null, error: null, status: 200 });

    const page = await IncidentDetailPage({
      params: Promise.resolve({ id: "incident-2" }),
    });

    render(page);

    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Acknowledge" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resolve" })).not.toBeInTheDocument();
  });
});
