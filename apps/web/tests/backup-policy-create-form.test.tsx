import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BackupPolicyCreateForm } from "../components/backup-policy-create-form";

const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh,
  }),
}));

describe("BackupPolicyCreateForm", () => {
  beforeEach(() => {
    refresh.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it("creates a backup policy without exposing arbitrary path inputs", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({ id: "policy-1" }),
    } as Response);
    const user = userEvent.setup();

    render(
      <BackupPolicyCreateForm
        deployments={[
          { id: "deployment-1", name: "whoami-demo", status: "running" },
          { id: "deployment-2", name: "miniflux-demo", status: "stopped" },
        ]}
      />,
    );

    expect(screen.getByText("Fixed to `local_agent_filesystem`. Arbitrary target paths are not accepted.")).toBeInTheDocument();
    expect(screen.queryByLabelText(/path/i)).not.toBeInTheDocument();

    await user.clear(screen.getByRole("textbox", { name: "Policy name" }));
    await user.type(screen.getByRole("textbox", { name: "Policy name" }), "whoami-nightly");
    await user.click(screen.getByLabelText("Deployment named volumes"));
    await user.click(screen.getByRole("button", { name: "Create backup policy" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/backup-policies",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            deploymentId: "deployment-2",
            name: "whoami-nightly",
            scopes: ["deployment_metadata", "deployment_compose_directory", "deployment_named_volumes"],
          }),
        }),
      );
    });
    expect(refresh).toHaveBeenCalled();
    expect(await screen.findByRole("status")).toHaveTextContent("Backup policy created.");
    expect(screen.getByRole("link", { name: "View policy" })).toHaveAttribute("href", "/backup-policies/policy-1");
  });
});
