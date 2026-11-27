import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { IncidentActionButtons } from "../components/incidents/IncidentActionButtons";

const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh,
  }),
}));

describe("IncidentActionButtons", () => {
  beforeEach(() => {
    refresh.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it("calls the correct endpoint for incident actions", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({ id: "incident-1" }),
    } as Response);
    const user = userEvent.setup();

    render(<IncidentActionButtons incidentId="incident-1" status="open" />);

    await user.click(screen.getByRole("button", { name: "Acknowledge" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/incidents/incident-1/acknowledge",
        expect.objectContaining({
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        }),
      );
    });
    expect(refresh).toHaveBeenCalled();
    expect(await screen.findByRole("status")).toHaveTextContent("Acknowledged incident.");
  });

  it("renders readable permission errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({}),
    } as Response);
    const user = userEvent.setup();

    render(<IncidentActionButtons incidentId="incident-2" status="resolved" />);

    await user.click(screen.getByRole("button", { name: "Close" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You do not have permission to perform this action.",
    );
  });
});
