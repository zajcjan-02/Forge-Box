import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AlertRuleCreateForm } from "../components/alert-rules/AlertRuleCreateForm";

const AGENTS = [
  {
    id: "agent-1",
    node_id: "node-1",
    node_name: "worker-1",
    name: "worker-1",
    version: "0.1.0",
    status: "online",
    last_seen_at: "2026-06-14T10:00:00Z",
    registered_at: "2026-06-14T09:00:00Z",
    created_at: "2026-06-14T09:00:00Z",
    updated_at: "2026-06-14T10:00:00Z",
  },
];

describe("AlertRuleCreateForm", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders only the safe curated form without custom command or URL options", () => {
    render(
      <AlertRuleCreateForm
        agents={AGENTS}
        deployments={[]}
        backupRuns={[]}
        restoreRuns={[]}
      />,
    );

    expect(screen.getByLabelText("Rule type")).toBeInTheDocument();
    expect(screen.getByLabelText("Rule name")).toBeInTheDocument();
    expect(screen.getByLabelText("Target")).toBeInTheDocument();
    expect(screen.queryByLabelText(/command/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/url/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/raw json/i)).not.toBeInTheDocument();
  });

  it("posts the curated payload for agent stale rules", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({
        id: "rule-1",
        name: "Agent stale",
      }),
    } as Response);
    const user = userEvent.setup();

    render(
      <AlertRuleCreateForm
        agents={AGENTS}
        deployments={[]}
        backupRuns={[]}
        restoreRuns={[]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Create alert rule" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/alert-rules",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: "Agent stale",
            ruleType: "agent_stale",
            severity: "warning",
            targetType: "agent",
            targetId: "agent-1",
            cooldownSeconds: 300,
            threshold: { staleAfterSeconds: 300 },
          }),
        },
      );
    });
    expect(await screen.findByRole("link", { name: "Open alert rule" })).toHaveAttribute(
      "href",
      "/alert-rules/rule-1",
    );
  });
});
