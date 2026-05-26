import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  LocalNodeActionButtons,
  type LocalNodeActionButtonConfig,
} from "../components/local-node-action-buttons";

const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh,
  }),
}));

describe("LocalNodeActionButtons", () => {
  beforeEach(() => {
    refresh.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it.each<[LocalNodeActionButtonConfig, string]>([
    [{ action: "refresh-host-info", label: "Refresh local host info" }, "/api/node-actions/refresh-host-info"],
    [{ action: "refresh-metrics", label: "Refresh local metrics" }, "/api/node-actions/refresh-metrics"],
  ])("calls %s and refreshes the page on success", async (action, expectedPath) => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true }),
    } as Response);
    const user = userEvent.setup();

    render(<LocalNodeActionButtons actions={[action]} />);

    await user.click(screen.getByRole("button", { name: action.label }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expectedPath,
        expect.objectContaining({
          method: "POST",
        }),
      );
    });
    expect(refresh).toHaveBeenCalled();
  });

  it("renders readable errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      json: async () => ({ error: "Refresh failed." }),
    } as Response);
    const user = userEvent.setup();

    render(
      <LocalNodeActionButtons
        actions={[{ action: "refresh-host-info", label: "Refresh local host info" }]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Refresh local host info" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Refresh failed.");
  });
});
