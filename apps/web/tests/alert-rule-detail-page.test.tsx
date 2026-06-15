import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getAlertRule: vi.fn(),
  getIncidents: vi.fn(),
  getLatestTargetHealth: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getAlertRule: apiMocks.getAlertRule,
  getIncidents: apiMocks.getIncidents,
  getLatestTargetHealth: apiMocks.getLatestTargetHealth,
}));

import AlertRuleDetailPage from "../app/alert-rules/[id]/page";

describe("AlertRuleDetailPage", () => {
  beforeEach(() => {
    apiMocks.getAlertRule.mockReset();
    apiMocks.getIncidents.mockReset();
    apiMocks.getLatestTargetHealth.mockReset();
  });

  it("renders the rule detail, related incidents, latest health, and redacted metadata", async () => {
    apiMocks.getAlertRule.mockResolvedValue({
      data: {
        id: "rule-1",
        name: "Deployment not running",
        rule_type: "deployment_not_running",
        severity: "critical",
        target_type: "deployment",
        target_id: "deployment-1",
        enabled: true,
        threshold: {},
        cooldown_seconds: 300,
        created_by_user_id: "user-1",
        created_at: "2026-06-14T09:00:00Z",
        updated_at: "2026-06-14T09:05:00Z",
        metadata: {
          join_token: "fb_join_secret",
        },
      },
      error: null,
      status: 200,
    });
    apiMocks.getIncidents.mockResolvedValue({
      data: [
        {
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
          metadata: {},
        },
      ],
      error: null,
      status: 200,
    });
    apiMocks.getLatestTargetHealth.mockResolvedValue({
      data: {
        id: "snapshot-1",
        target_type: "deployment",
        target_id: "deployment-1",
        status: "unhealthy",
        summary: "Deployment runtime status is stopped.",
        observed_at: "2026-06-14T10:00:00Z",
        created_at: "2026-06-14T10:00:00Z",
        source: "agent",
        metadata: {
          agent_token: "fb_agent_secret",
        },
      },
      error: null,
      status: 200,
    });

    const page = await AlertRuleDetailPage({
      params: Promise.resolve({ id: "rule-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Deployment not running" })).toBeInTheDocument();
    expect(screen.getByText("Rule definition, target scope, threshold values, and related incidents.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "deployment-1" })).toHaveAttribute("href", "/deployments/deployment-1");
    expect(screen.getByRole("heading", { name: "Related Incidents" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Deployment not running: whoami-demo" })).toHaveAttribute(
      "href",
      "/incidents/incident-1",
    );
    expect(screen.getByRole("heading", { name: "Latest Target Health" })).toBeInTheDocument();
    expect(screen.queryByText("fb_join_secret")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
    expect(screen.getAllByText(/redacted-key/i).length).toBeGreaterThan(0);
  });
});
