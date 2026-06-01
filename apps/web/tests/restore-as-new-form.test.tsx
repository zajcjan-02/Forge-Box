import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RestoreAsNewForm } from "../components/restore-as-new-form";

const AGENTS = [
  {
    id: "agent-1",
    node_id: "node-1",
    node_name: "simulated-node",
    name: "simulated-agent",
    version: "0.1.0",
    status: "online",
    last_seen_at: "2026-05-23T10:05:00Z",
    registered_at: "2026-05-23T10:00:00Z",
    created_at: "2026-05-23T10:00:00Z",
    updated_at: "2026-05-23T10:05:00Z",
  },
];

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

describe("RestoreAsNewForm", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders the safe restore form without a destructive mode selector", () => {
    render(
      <RestoreAsNewForm
        backupRunId="run-1"
        agents={AGENTS}
        defaultDeploymentName="whoami-restored"
      />,
    );

    expect(screen.getByLabelText("Agent")).toBeInTheDocument();
    expect(screen.getByLabelText("New deployment name")).toBeInTheDocument();
    expect(screen.getByText("restore as new deployment")).toBeInTheDocument();
    expect(screen.getByText("This creates a new deployment. It will not overwrite the original deployment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restore as new deployment" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: /mode/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/existing deployment/i)).not.toBeInTheDocument();
  });

  it("shows a client-side validation error for unsafe deployment names", async () => {
    const user = userEvent.setup();

    render(
      <RestoreAsNewForm
        backupRunId="run-1"
        agents={AGENTS}
        defaultDeploymentName="whoami-restored"
      />,
    );

    await user.clear(screen.getByLabelText("New deployment name"));
    await user.type(screen.getByLabelText("New deployment name"), "Bad_Name");
    await user.click(screen.getByRole("button", { name: "Restore as new deployment" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Deployment name must use lowercase letters, numbers, and hyphens only.",
    );
    expect(fetch).not.toHaveBeenCalled();
  });

  it("posts the correct payload and shows returned links", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({
        restore_run: { id: "restore-1" },
        job: { id: "job-1" },
      }),
    } as Response);
    const user = userEvent.setup();

    render(
      <RestoreAsNewForm
        backupRunId="run-1"
        agents={AGENTS}
        defaultDeploymentName="whoami-restored"
      />,
    );

    await user.clear(screen.getByLabelText("New deployment name"));
    await user.type(screen.getByLabelText("New deployment name"), "whoami-restored");
    await user.click(screen.getByRole("button", { name: "Restore as new deployment" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith("/api/backup-runs/run-1/restore-as-new", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agentId: "agent-1",
          newDeploymentName: "whoami-restored",
        }),
      });
    });
    expect(await screen.findByRole("link", { name: "Open restore run" })).toHaveAttribute(
      "href",
      "/restore-runs/restore-1",
    );
    expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute("href", "/jobs/job-1");
  });
});
