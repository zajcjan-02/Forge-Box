import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getIncidents: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getIncidents: apiMocks.getIncidents,
}));

import IncidentsPage from "../app/incidents/page";

describe("IncidentsPage", () => {
  beforeEach(() => {
    apiMocks.getIncidents.mockReset();
  });

  it("renders the incident list and applies search-param filters", async () => {
    apiMocks.getIncidents.mockResolvedValue({
      data: [
        {
          id: "incident-1",
          rule_id: "rule-1",
          target_type: "deployment",
          target_id: "deployment-1",
          severity: "critical",
          status: "open",
          title: "Deployment not running: whoami-demo",
          summary: "Deployment health snapshot reports a non-running state.",
          first_seen_at: "2026-06-14T10:00:00Z",
          last_seen_at: "2026-06-14T10:01:00Z",
          acknowledged_at: null,
          resolved_at: null,
          closed_at: null,
          created_at: "2026-06-14T10:00:00Z",
          updated_at: "2026-06-14T10:01:00Z",
          metadata: {},
        },
      ],
      error: null,
      status: 200,
    });

    const page = await IncidentsPage({
      searchParams: Promise.resolve({
        status: "open",
        severity: "critical",
        target_type: "deployment",
      }),
    });

    render(page);

    expect(apiMocks.getIncidents).toHaveBeenCalledWith({
      status: "open",
      severity: "critical",
      targetType: "deployment",
      limit: 50,
    });
    expect(screen.getByRole("heading", { name: "Incidents" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Incidents" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Deployment not running: whoami-demo" })).toHaveAttribute(
      "href",
      "/incidents/incident-1",
    );
  });

  it("shows an API error state instead of crashing", async () => {
    apiMocks.getIncidents.mockResolvedValue({
      data: null,
      error: "Incident list failed.",
      status: 503,
    });

    const page = await IncidentsPage({
      searchParams: Promise.resolve({}),
    });

    render(page);

    expect(screen.getByText("Incidents could not be loaded.")).toBeInTheDocument();
    expect(screen.getByText("Incident list failed.")).toBeInTheDocument();
  });
});
