import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getAuditEvent: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getAuditEvent: apiMocks.getAuditEvent,
}));

import ActivityDetailPage from "../app/activity/[id]/page";

describe("ActivityDetailPage", () => {
  beforeEach(() => {
    apiMocks.getAuditEvent.mockReset();
  });

  it("renders the audit detail view with redacted metadata only", async () => {
    apiMocks.getAuditEvent.mockResolvedValue({
      data: {
        id: "event-1",
        event_type: "secret.used_for_deployment",
        actor_type: "user",
        actor_id: "user-1",
        actor_display: "Operator One",
        resource_type: "secret",
        resource_id: "secret-1",
        outcome: "success",
        severity: "warning",
        correlation_id: "corr-1",
        request_id: "req-1",
        message: "Used fb_agent_secret during deploy.",
        metadata: {
          encrypted_value: "ciphertext",
          authorization: "Bearer abcdefghiJKL12345",
          nested: {
            sessionToken: "opaque-session-token",
            safe: "ok",
          },
        },
        ip_address: "127.0.0.1",
        user_agent: "ForgeBox Web Test",
        created_at: "2026-06-09T10:00:00Z",
      },
      error: null,
      status: 200,
    });

    const page = await ActivityDetailPage({
      params: Promise.resolve({ id: "event-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "secret.used_for_deployment" })).toBeInTheDocument();
    expect(screen.getByText("event-1")).toBeInTheDocument();
    expect(screen.getAllByText("Operator One").length).toBeGreaterThan(0);
    expect(screen.getByText("secret:secret-1")).toBeInTheDocument();
    expect(screen.getByText("warning")).toBeInTheDocument();
    expect(screen.getByText("success")).toBeInTheDocument();
    expect(screen.getByText("Used [redacted-token] during deploy.")).toBeInTheDocument();
    expect(screen.getByText("corr-1")).toBeInTheDocument();
    expect(screen.getByText("req-1")).toBeInTheDocument();
    expect(screen.getByText("2026-06-09T10:00:00Z")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Related resource activity" })).toHaveAttribute(
      "href",
      "/activity?resource_type=secret&resource_id=secret-1",
    );
    expect(screen.getAllByText(/redacted-key/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/"safe": "ok"/)).toBeInTheDocument();
    expect(screen.queryByText("ciphertext")).not.toBeInTheDocument();
    expect(screen.queryByText("Bearer abcdefghiJKL12345")).not.toBeInTheDocument();
    expect(screen.queryByText("opaque-session-token")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
  });

  it("renders an error state when the audit detail API fails", async () => {
    apiMocks.getAuditEvent.mockResolvedValue({
      data: null,
      error: "Audit event not found.",
      status: 404,
    });

    const page = await ActivityDetailPage({
      params: Promise.resolve({ id: "missing-event" }),
    });

    render(page);

    expect(screen.getByText("Activity event not found.")).toBeInTheDocument();
    expect(screen.getByText("Audit event not found.")).toBeInTheDocument();
  });
});
