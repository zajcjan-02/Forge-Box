import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getAuditEvents: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getAuditEvents: apiMocks.getAuditEvents,
}));

import ActivityPage from "../app/activity/page";

describe("ActivityPage", () => {
  beforeEach(() => {
    apiMocks.getAuditEvents.mockReset();
  });

  it("renders filters, scoped badges, and event rows with redaction", async () => {
    apiMocks.getAuditEvents.mockResolvedValue({
      data: [
        {
          id: "event-1",
          event_type: "secret.created",
          actor_type: "user",
          actor_id: "user-1",
          actor_display: "Operator One",
          resource_type: "secret",
          resource_id: "secret-1",
          outcome: "success",
          severity: "critical",
          correlation_id: "corr-1",
          request_id: "req-1",
          message: "Stored fb_agent_secret for deployment use.",
          metadata: {},
          ip_address: null,
          user_agent: null,
          created_at: "2026-06-09T10:00:00Z",
        },
      ],
      error: null,
      status: 200,
    });

    const page = await ActivityPage({
      searchParams: Promise.resolve({
        event_type: "secret.created",
        actor_type: "user",
        resource_type: "secret",
        outcome: "success",
        severity: "critical",
        resource_id: "secret-1",
      }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Activity" })).toBeInTheDocument();
    expect(screen.getByLabelText("Event Type")).toHaveValue("secret.created");
    expect(screen.getByLabelText("Actor Type")).toHaveValue("user");
    expect(screen.getByLabelText("Resource Type")).toHaveValue("secret");
    expect(screen.getByLabelText("Outcome")).toHaveValue("success");
    expect(screen.getByLabelText("Severity")).toHaveValue("critical");
    expect(screen.getByText("Scoped filters")).toBeInTheDocument();
    expect(screen.getByText("Resource ID: secret-1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "secret.created" })).toHaveAttribute("href", "/activity/event-1");
    expect(screen.getByText("Operator One")).toBeInTheDocument();
    expect(screen.getByText("secret:secret-1")).toBeInTheDocument();
    expect(screen.getAllByText("success").length).toBeGreaterThan(0);
    expect(screen.getAllByText("critical").length).toBeGreaterThan(0);
    expect(screen.getByText("corr-1")).toBeInTheDocument();
    expect(screen.getByText("Stored [redacted-token] for deployment use.")).toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
  });

  it("renders an empty state when there are no events", async () => {
    apiMocks.getAuditEvents.mockResolvedValue({
      data: [],
      error: null,
      status: 200,
    });

    const page = await ActivityPage({
      searchParams: Promise.resolve({}),
    });

    render(page);

    expect(screen.getByText("No activity events found.")).toBeInTheDocument();
  });

  it("renders unknown outcome and severity values gracefully", async () => {
    apiMocks.getAuditEvents.mockResolvedValue({
      data: [
        {
          id: "event-2",
          event_type: "system.custom_event",
          actor_type: "unknown",
          actor_id: null,
          actor_display: null,
          resource_type: "system",
          resource_id: null,
          outcome: "mystery_outcome",
          severity: "catastrophic",
          correlation_id: null,
          request_id: null,
          message: "Custom event arrived.",
          metadata: {},
          ip_address: null,
          user_agent: null,
          created_at: "2026-06-09T10:01:00Z",
        },
      ],
      error: null,
      status: 200,
    });

    const page = await ActivityPage({
      searchParams: Promise.resolve({}),
    });

    render(page);

    expect(screen.getByText("mystery_outcome")).toBeInTheDocument();
    expect(screen.getByText("catastrophic")).toBeInTheDocument();
  });

  it("renders an error state when the audit API fails", async () => {
    apiMocks.getAuditEvents.mockResolvedValue({
      data: null,
      error: "Audit backend unavailable.",
      status: 503,
    });

    const page = await ActivityPage({
      searchParams: Promise.resolve({}),
    });

    render(page);

    expect(screen.getByText("Activity could not be loaded.")).toBeInTheDocument();
    expect(screen.getByText("Audit backend unavailable.")).toBeInTheDocument();
  });
});
