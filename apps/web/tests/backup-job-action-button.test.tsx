import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BackupJobActionButton } from "../components/backup-job-action-button";

const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh,
  }),
}));

describe("BackupJobActionButton", () => {
  beforeEach(() => {
    refresh.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it.each([
    {
      label: "Run manual backup",
      requestPath: "/api/backup-policies/policy-1/runs",
      successMessage: "Manual backup queued.",
    },
    {
      label: "Verify backup artifact",
      requestPath: "/api/backup-runs/run-1/verify",
      successMessage: "Backup verification queued.",
    },
  ])("posts %s and refreshes on success", async ({ label, requestPath, successMessage }) => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({
        backup_run: { id: "run-1" },
        job: { id: "job-1" },
      }),
    } as Response);
    const user = userEvent.setup();

    render(<BackupJobActionButton label={label} requestPath={requestPath} successMessage={successMessage} />);

    await user.click(screen.getByRole("button", { name: label }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        requestPath,
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({}),
        }),
      );
    });
    expect(refresh).toHaveBeenCalled();
    expect(await screen.findByRole("status")).toHaveTextContent(successMessage);
    expect(screen.getByRole("link", { name: "View run" })).toHaveAttribute("href", "/backup-runs/run-1");
    expect(screen.getByRole("link", { name: "View job" })).toHaveAttribute("href", "/jobs/job-1");
  });

  it("renders readable errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      json: async () => ({ error: "Backup action failed." }),
    } as Response);
    const user = userEvent.setup();

    render(
      <BackupJobActionButton
        label="Run manual backup"
        requestPath="/api/backup-policies/policy-1/runs"
        successMessage="Manual backup queued."
      />,
    );

    await user.click(screen.getByRole("button", { name: "Run manual backup" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Backup action failed.");
  });
});
