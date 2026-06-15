import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getAlertRules: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getAlertRules: apiMocks.getAlertRules,
}));

import AlertRulesPage from "../app/alert-rules/page";

describe("AlertRulesPage", () => {
  beforeEach(() => {
    apiMocks.getAlertRules.mockReset();
  });

  it("renders alert rules and applies filter params", async () => {
    apiMocks.getAlertRules.mockResolvedValue({
      data: [
        {
          id: "rule-1",
          name: "Agent stale",
          rule_type: "agent_stale",
          severity: "warning",
          target_type: "agent",
          target_id: "agent-1",
          enabled: true,
          threshold: { stale_after_seconds: 300 },
          cooldown_seconds: 300,
          created_by_user_id: "user-1",
          created_at: "2026-06-14T09:00:00Z",
          updated_at: "2026-06-14T09:00:00Z",
          metadata: {},
        },
      ],
      error: null,
      status: 200,
    });

    const page = await AlertRulesPage({
      searchParams: Promise.resolve({
        rule_type: "agent_stale",
        severity: "warning",
        enabled: "true",
      }),
    });

    render(page);

    expect(apiMocks.getAlertRules).toHaveBeenCalledWith({
      ruleType: "agent_stale",
      severity: "warning",
      enabled: true,
      limit: 50,
    });
    expect(screen.getByRole("heading", { name: "Alert Rules", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Agent stale" })).toHaveAttribute("href", "/alert-rules/rule-1");
    expect(screen.getByRole("link", { name: "Create alert rule" })).toHaveAttribute("href", "/alert-rules/new");
  });
});
