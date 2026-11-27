import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SecretCreateForm } from "../components/secret-create-form";

const push = vi.fn();
const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push,
    refresh,
  }),
}));

describe("SecretCreateForm", () => {
  beforeEach(() => {
    push.mockReset();
    refresh.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders the create form and submits metadata plus the write-only value", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({ id: "secret-1" }),
    } as Response);
    const user = userEvent.setup();

    render(<SecretCreateForm />);

    expect(screen.getByText(/never shown again/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Name" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Description" })).toBeInTheDocument();
    expect(screen.getByLabelText("Secret value")).toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: "Name" }), "whoami-admin-password");
    await user.type(screen.getByRole("textbox", { name: "Description" }), "Admin password");
    await user.type(screen.getByLabelText("Secret value"), "super-secret-value");
    await user.click(screen.getByRole("button", { name: "Create secret" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/secrets",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            name: "whoami-admin-password",
            description: "Admin password",
            value: "super-secret-value",
            scope: "global",
          }),
        }),
      );
    });

    expect(push).toHaveBeenCalledWith("/secrets/secret-1");
    expect(refresh).toHaveBeenCalled();
    expect(screen.queryByDisplayValue("super-secret-value")).not.toBeInTheDocument();
  });
});
