import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  RuntimeActionButtons,
  type RuntimeActionButtonConfig,
} from "../components/runtime-action-buttons";

describe("RuntimeActionButtons", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it.each<
    [string, RuntimeActionButtonConfig, Record<string, unknown>, string, string]
  >([
    [
      "inspect",
      {
        action: "inspect",
        label: "Inspect runtime capabilities",
        requestPath: "/api/runtime-actions/inspect",
        requestBody: { agentId: "agent-1" },
      },
      { job: { id: "job-1" } },
      "View job",
      "/jobs/job-1",
    ],
    [
      "deploy",
      {
        action: "deploy",
        label: "Deploy smoke app",
        requestPath: "/api/runtime-actions/deploy",
        requestBody: { agentId: "agent-1" },
      },
      { job: { id: "job-2" }, deployment: { id: "deployment-1" } },
      "View deployment",
      "/deployments/deployment-1",
    ],
    [
      "refresh",
      {
        action: "refresh",
        label: "Refresh status",
        requestPath: "/api/deployment-actions/refresh",
        requestBody: { deploymentId: "deployment-2" },
      },
      { job: { id: "job-3" }, deployment: { id: "deployment-2" } },
      "View deployment",
      "/deployments/deployment-2",
    ],
  ])("calls the %s helper route and shows returned links", async (_name, action, payload, linkLabel, expectedPath) => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => payload,
    } as Response);
    const user = userEvent.setup();

    render(<RuntimeActionButtons actions={[action]} />);

    await user.click(screen.getByRole("button", { name: action.label }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        action.requestPath,
        expect.objectContaining({
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(action.requestBody ?? {}),
        }),
      );
    });
    expect(await screen.findByRole("status")).toHaveTextContent(`${action.label} queued.`);
    expect(screen.getByRole("link", { name: linkLabel })).toHaveAttribute("href", expectedPath);
  });

  it("renders readable errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      json: async () => ({ error: "Docker unavailable." }),
    } as Response);
    const user = userEvent.setup();

    render(
      <RuntimeActionButtons
        actions={[
          {
            action: "inspect",
            label: "Inspect runtime capabilities",
            requestPath: "/api/runtime-actions/inspect",
            requestBody: { agentId: "agent-1" },
          },
        ]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Inspect runtime capabilities" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Docker unavailable.");
  });

  it("shows a permission denied message for 403 responses", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({}),
    } as Response);
    const user = userEvent.setup();

    render(
      <RuntimeActionButtons
        actions={[
          {
            action: "inspect",
            label: "Inspect runtime capabilities",
            requestPath: "/api/runtime-actions/inspect",
            requestBody: { agentId: "agent-1" },
          },
        ]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Inspect runtime capabilities" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You do not have permission to perform this action.",
    );
  });
});
