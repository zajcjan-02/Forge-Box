import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DeployTemplateForm } from "../components/deploy-template-form";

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

describe("DeployTemplateForm", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders the minimal safe deploy form without unsafe customization fields", () => {
    render(<DeployTemplateForm templateId="whoami" agents={AGENTS} />);

    expect(screen.getByLabelText("Agent")).toBeInTheDocument();
    expect(screen.getByLabelText("Deployment name")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Deploy template" })).toBeInTheDocument();
    expect(screen.queryByLabelText(/image/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/ports/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/compose yaml/i)).not.toBeInTheDocument();
  });

  it("shows a client-side validation error for unsafe deployment names", async () => {
    const user = userEvent.setup();

    render(<DeployTemplateForm templateId="whoami" agents={AGENTS} />);

    await user.clear(screen.getByLabelText("Deployment name"));
    await user.type(screen.getByLabelText("Deployment name"), "Bad_Name");
    await user.click(screen.getByRole("button", { name: "Deploy template" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Deployment name must use lowercase letters, numbers, and hyphens only.",
    );
    expect(fetch).not.toHaveBeenCalled();
  });

  it("posts the correct payload and shows returned links", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({
        deployment: { id: "deployment-1" },
        job: { id: "job-1" },
      }),
    } as Response);
    const user = userEvent.setup();

    render(<DeployTemplateForm templateId="whoami" agents={AGENTS} />);

    await user.clear(screen.getByLabelText("Deployment name"));
    await user.type(screen.getByLabelText("Deployment name"), "whoami-demo");
    await user.click(screen.getByRole("button", { name: "Deploy template" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/app-templates/whoami/deploy",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            agentId: "agent-1",
            deploymentName: "whoami-demo",
          }),
        },
      );
    });
    expect(await screen.findByRole("link", { name: "Open deployment" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute(
      "href",
      "/jobs/job-1",
    );
  });
});
