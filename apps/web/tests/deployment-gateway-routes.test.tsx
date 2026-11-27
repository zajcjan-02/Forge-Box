import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DeploymentGatewayRoutes } from "../components/deployment-gateway-routes";

const BASE_ROUTE = {
  id: "route-1",
  deployment_id: "deployment-1",
  node_id: "node-1",
  agent_id: "agent-1",
  route_slug: "whoami-demo",
  public_path: "/apps/whoami-demo",
  local_url: "http://localhost:8080/apps/whoami-demo",
  upstream_url: "http://host.docker.internal:18081",
  status: "pending" as const,
  metadata: { token_hash: "deadbeef" },
  created_at: "2026-05-26T10:00:00Z",
  updated_at: "2026-05-26T10:00:00Z",
  last_applied_at: null,
  disabled_at: null,
  removed_at: null,
};

describe("DeploymentGatewayRoutes", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("renders the create route form and empty fallback", () => {
    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[]}
      />,
    );

    expect(screen.getByRole("heading", { name: "Gateway Routes" })).toBeInTheDocument();
    expect(screen.getByLabelText("Route slug")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create route" })).toBeInTheDocument();
    expect(screen.getByText("No gateway route configured.")).toBeInTheDocument();
  });

  it("renders an existing route with slug, status, and local URL", () => {
    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[BASE_ROUTE]}
      />,
    );

    expect(screen.getByText("whoami-demo")).toBeInTheDocument();
    expect(screen.getByText("/apps/whoami-demo")).toBeInTheDocument();
    expect(screen.getAllByText("pending").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "http://localhost:8080/apps/whoami-demo" })).toHaveAttribute(
      "href",
      "http://localhost:8080/apps/whoami-demo",
    );
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
  });

  it("creates a route through the gateway action helper", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => BASE_ROUTE,
    } as Response);
    const user = userEvent.setup();

    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Create route" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/gateway-actions/create",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            deploymentId: "deployment-1",
            routeSlug: "whoami-demo",
          }),
        },
      );
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Gateway route whoami-demo created.");
  });

  it("applies a route through the gateway action helper", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      json: async () => ({
        ...BASE_ROUTE,
        status: "active",
        last_applied_at: "2026-05-26T10:05:00Z",
      }),
    } as Response);
    const user = userEvent.setup();

    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[BASE_ROUTE]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Apply" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/gateway-actions/apply",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ routeId: "route-1" }),
        }),
      );
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Gateway route whoami-demo applied.");
  });

  it("disables a route through the gateway action helper and reloads config", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          ...BASE_ROUTE,
          status: "disabled",
          disabled_at: "2026-05-26T10:05:00Z",
        }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          applied: true,
          route_count: 0,
          route_ids: [],
          applied_at: "2026-05-26T10:05:10Z",
        }),
      } as Response);
    const user = userEvent.setup();

    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[BASE_ROUTE]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Disable" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenNthCalledWith(
        1,
        "/api/gateway-actions/disable",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ routeId: "route-1" }),
        }),
      );
      expect(fetch).toHaveBeenNthCalledWith(
        2,
        "/api/gateway-actions/apply-config",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({}),
        }),
      );
    });
  });

  it("removes a route through the gateway action helper and reloads config", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          ...BASE_ROUTE,
          status: "removed",
          removed_at: "2026-05-26T10:05:00Z",
        }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          applied: true,
          route_count: 0,
          route_ids: [],
          applied_at: "2026-05-26T10:05:10Z",
        }),
      } as Response);
    const user = userEvent.setup();

    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[BASE_ROUTE]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() => {
      expect(fetch).toHaveBeenNthCalledWith(
        1,
        "/api/gateway-actions/remove",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ routeId: "route-1" }),
        }),
      );
      expect(fetch).toHaveBeenNthCalledWith(
        2,
        "/api/gateway-actions/apply-config",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({}),
        }),
      );
    });
  });

  it("renders readable gateway errors", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      json: async () => ({ error: "Gateway unavailable." }),
    } as Response);
    const user = userEvent.setup();

    render(
      <DeploymentGatewayRoutes
        deploymentId="deployment-1"
        deploymentName="whoami-demo"
        initialRoutes={[]}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Create route" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Gateway unavailable.");
  });
});
