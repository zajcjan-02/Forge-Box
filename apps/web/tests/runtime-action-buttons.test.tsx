import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  RuntimeActionButtons,
  type RuntimeActionButtonConfig,
} from "../components/runtime-action-buttons";

const push = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push,
  }),
}));

describe("RuntimeActionButtons", () => {
  beforeEach(() => {
    push.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it.each<
    [string, RuntimeActionButtonConfig, Record<string, unknown>, string]
  >([
    [
      "inspect",
      { action: "inspect", label: "Inspect runtime capabilities", successTarget: "job" },
      { job: { id: "job-1" } },
      "/jobs/job-1",
    ],
    [
      "deploy",
      { action: "deploy", label: "Deploy smoke app", successTarget: "deployment" },
      { deployment: { id: "deployment-1" } },
      "/deployments/deployment-1",
    ],
    [
      "list",
      { action: "list", label: "List smoke deployments", successTarget: "job" },
      { job: { id: "job-2" } },
      "/jobs/job-2",
    ],
    [
      "stop",
      { action: "stop", label: "Stop smoke app", successTarget: "deployment" },
      { deployment: { id: "deployment-2" } },
      "/deployments/deployment-2",
    ],
    [
      "remove",
      { action: "remove", label: "Remove smoke app", successTarget: "deployment" },
      { deployment: { id: "deployment-3" } },
      "/deployments/deployment-3",
    ],
  ])("calls the %s helper route and navigates on success", async (_name, action, payload, expectedPath) => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => payload,
    } as Response);
    const user = userEvent.setup();

    render(<RuntimeActionButtons agentId="agent-1" actions={[action]} />);

    await user.click(screen.getByRole("button", { name: action.label }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        `/api/runtime-actions/${action.action}`,
        expect.objectContaining({
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ agentId: "agent-1" }),
        }),
      );
    });
    expect(push).toHaveBeenCalledWith(expectedPath);
  });

  it("renders readable errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      json: async () => ({ error: "Docker unavailable." }),
    } as Response);
    const user = userEvent.setup();

    render(
      <RuntimeActionButtons
        agentId="agent-1"
        actions={[
          {
            action: "inspect",
            label: "Inspect runtime capabilities",
            successTarget: "job",
          },
        ]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Inspect runtime capabilities" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Docker unavailable.");
  });
});
