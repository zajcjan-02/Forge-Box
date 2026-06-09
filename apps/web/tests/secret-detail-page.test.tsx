import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getSecret: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getSecret: apiMocks.getSecret,
}));

import SecretDetailPage from "../app/secrets/[id]/page";

describe("SecretDetailPage", () => {
  beforeEach(() => {
    apiMocks.getSecret.mockReset();
  });

  it("renders secret metadata and delete controls without exposing plaintext or ciphertext", async () => {
    apiMocks.getSecret.mockResolvedValue({
      id: "secret-1",
      name: "whoami-admin-password",
      scope: "global",
      description: "Admin password for the parameterized template",
      metadata: {
        encrypted_value: "ciphertext",
        value: "super-secret-value",
      },
      created_at: "2026-06-04T09:00:00Z",
      updated_at: "2026-06-04T09:00:00Z",
      last_used_at: null,
      deleted_at: null,
    });

    const page = await SecretDetailPage({
      params: Promise.resolve({ id: "secret-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "whoami-admin-password" })).toBeInTheDocument();
    expect(screen.getByText("Admin password for the parameterized template")).toBeInTheDocument();
    expect(screen.getByText("global")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Not used yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open activity" })).toHaveAttribute(
      "href",
      "/activity?resource_type=secret&resource_id=secret-1",
    );
    expect(screen.getByRole("button", { name: "Delete secret" })).toBeInTheDocument();
    expect(screen.queryByText("ciphertext")).not.toBeInTheDocument();
    expect(screen.queryByText("super-secret-value")).not.toBeInTheDocument();
    expect(screen.queryByText("encrypted_value")).not.toBeInTheDocument();
  });
});
