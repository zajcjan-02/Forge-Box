import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getSecrets: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getSecrets: apiMocks.getSecrets,
}));

import SecretsPage from "../app/secrets/page";

describe("SecretsPage", () => {
  beforeEach(() => {
    apiMocks.getSecrets.mockReset();
  });

  it("renders stored secret metadata without exposing secret values", async () => {
    apiMocks.getSecrets.mockResolvedValue([
      {
        id: "secret-1",
        name: "whoami-admin-password",
        scope: "global",
        description: "Admin password for Whoami",
        metadata: {
          encrypted_value: "ciphertext",
        },
        created_at: "2026-06-04T09:00:00Z",
        updated_at: "2026-06-04T09:00:00Z",
        last_used_at: "2026-06-05T10:30:00Z",
        deleted_at: null,
      },
    ]);

    const page = await SecretsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Secrets" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create secret" })).toHaveAttribute("href", "/secrets/new");
    expect(screen.getByRole("link", { name: "whoami-admin-password" })).toHaveAttribute("href", "/secrets/secret-1");
    expect(screen.getByText("Admin password for Whoami")).toBeInTheDocument();
    expect(screen.getByText("global")).toBeInTheDocument();
    expect(screen.getByText("2026-06-04T09:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("2026-06-05T10:30:00Z")).toBeInTheDocument();
    expect(screen.getByText("active")).toBeInTheDocument();
    expect(screen.queryByText("ciphertext")).not.toBeInTheDocument();
    expect(screen.queryByText("encrypted_value")).not.toBeInTheDocument();
  });
});
