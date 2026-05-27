"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import type { GatewayRouteRecord } from "../lib/api";
import { DataTable } from "./ui/DataTable";
import { EmptyState } from "./ui/EmptyState";
import { StatusBadge } from "./status/StatusBadge";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";

type DeploymentGatewayRoutesProps = {
  deploymentId: string;
  deploymentName: string;
  initialRoutes: GatewayRouteRecord[];
};

type GatewayAction = "create" | "apply" | "disable" | "remove";

type GatewayActionResponse = {
  error?: string;
} & Partial<GatewayRouteRecord>;

const GATEWAY_ROUTE_PATTERN = /^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/;
const ACTION_PAST_TENSE: Record<Exclude<GatewayAction, "create">, string> = {
  apply: "applied",
  disable: "disabled",
  remove: "removed",
};

function suggestRouteSlug(deploymentName: string): string {
  const normalized = deploymentName
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const clipped = normalized.slice(0, 63).replace(/-+$/g, "");
  return clipped.length >= 3 ? clipped : "gateway-demo";
}

function sortRoutes(routes: GatewayRouteRecord[]): GatewayRouteRecord[] {
  return [...routes].sort((left, right) => {
    const createdAtCompare = right.created_at.localeCompare(left.created_at);
    if (createdAtCompare !== 0) {
      return createdAtCompare;
    }
    return left.route_slug.localeCompare(right.route_slug);
  });
}

function getErrorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const candidate = payload as { error?: unknown };
    if (typeof candidate.error === "string") {
      return candidate.error;
    }
  }
  return fallback;
}

export function DeploymentGatewayRoutes({
  deploymentId,
  deploymentName,
  initialRoutes,
}: DeploymentGatewayRoutesProps) {
  const [routes, setRoutes] = useState(() => sortRoutes(initialRoutes));
  const [routeSlug, setRouteSlug] = useState(() => suggestRouteSlug(deploymentName));
  const [pendingAction, setPendingAction] = useState<GatewayAction | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  function upsertRoute(route: GatewayRouteRecord) {
    setRoutes((currentRoutes) => {
      const existingIndex = currentRoutes.findIndex((currentRoute) => currentRoute.id === route.id);
      if (existingIndex === -1) {
        return sortRoutes([route, ...currentRoutes]);
      }

      const nextRoutes = [...currentRoutes];
      nextRoutes[existingIndex] = route;
      return sortRoutes(nextRoutes);
    });
  }

  async function requestGatewayAction(
    action: GatewayAction | "apply-config",
    payload: Record<string, string> = {},
  ) {
    const response = await fetch(`/api/gateway-actions/${action}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    const responsePayload = (await response.json().catch(() => null)) as GatewayActionResponse | null;
    if (!response.ok || !responsePayload) {
      throw new Error(getErrorMessage(responsePayload, "Gateway action request failed."));
    }
    return responsePayload;
  }

  async function handleCreateRoute(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedRouteSlug = routeSlug.trim();

    if (!GATEWAY_ROUTE_PATTERN.test(trimmedRouteSlug)) {
      setErrorMessage("Route slug must use lowercase letters, numbers, and hyphens only.");
      setSuccessMessage(null);
      return;
    }

    setPendingAction("create");
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const payload = (await requestGatewayAction("create", {
        deploymentId,
        routeSlug: trimmedRouteSlug,
      })) as GatewayRouteRecord;
      upsertRoute(payload);
      setSuccessMessage(`Gateway route ${payload.route_slug} created.`);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "Gateway action request failed.");
    } finally {
      setPendingAction(null);
    }
  }

  async function handleRouteAction(action: Exclude<GatewayAction, "create">, routeId: string) {
    setPendingAction(action);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const route = (await requestGatewayAction(action, { routeId })) as GatewayRouteRecord;
      upsertRoute(route);

      if (action === "disable" || action === "remove") {
        try {
          await requestGatewayAction("apply-config");
          setSuccessMessage(
            `Gateway route ${route.route_slug} ${ACTION_PAST_TENSE[action]} and gateway config reloaded.`,
          );
        } catch (error) {
          setSuccessMessage(`Gateway route ${route.route_slug} ${ACTION_PAST_TENSE[action]}.`);
          setErrorMessage(
            error instanceof Error
              ? `${error.message} The route record was updated, but the gateway config may still need a reload.`
              : "The route record was updated, but the gateway config may still need a reload.",
          );
        }
        return;
      }

      setSuccessMessage(`Gateway route ${route.route_slug} ${ACTION_PAST_TENSE[action]}.`);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "Gateway action request failed.");
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <Card
      title="Gateway Routes"
      description="Create and manage local-only gateway routes for this deployment. Local URLs stay on http://localhost:8080 and upstreams remain ForgeBox-derived."
    >
      <div className="space-y-5">
        {errorMessage ? (
          <div
            role="alert"
            className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
          >
            {errorMessage}
          </div>
        ) : null}
        {successMessage ? (
          <div
            role="status"
            className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
          >
            {successMessage}
          </div>
        ) : null}
        <form className="grid gap-4 rounded-2xl border border-slate-800 bg-slate-950/50 p-4 lg:grid-cols-[minmax(0,1fr)_auto]" onSubmit={(event) => void handleCreateRoute(event)}>
          <div className="space-y-2">
            <label htmlFor="gateway-route-slug" className="text-sm font-medium text-slate-200">
              Route slug
            </label>
            <input
              id="gateway-route-slug"
              type="text"
              value={routeSlug}
              onChange={(event) => setRouteSlug(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
            />
            <p className="text-xs text-slate-500">{`Suggested local URL: http://localhost:8080/apps/${routeSlug.trim() || suggestRouteSlug(deploymentName)}`}</p>
          </div>
          <div className="flex items-end">
            <Button type="submit" variant="primary" disabled={pendingAction !== null}>
              {pendingAction === "create" ? "Creating route..." : "Create route"}
            </Button>
          </div>
        </form>
        {routes.length === 0 ? (
          <EmptyState
            title="No gateway route configured."
            description="Create a route to expose this deployment through the local ForgeBox gateway."
          />
        ) : (
          <DataTable aria-label="Gateway routes">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Slug</th>
                <th className="px-4 py-3 font-medium">Public path</th>
                <th className="px-4 py-3 font-medium">Local URL</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Last applied</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {routes.map((route) => (
                <tr key={route.id} className="align-top hover:bg-slate-900/70">
                  <td className="px-4 py-4 font-medium text-white">{route.route_slug}</td>
                  <td className="px-4 py-4 font-mono text-xs text-slate-300">{route.public_path}</td>
                  <td className="px-4 py-4">
                    <a
                      href={route.local_url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-mono text-xs text-sky-300 hover:text-sky-200"
                    >
                      {route.local_url}
                    </a>
                  </td>
                  <td className="px-4 py-4">
                    <StatusBadge status={route.status} />
                  </td>
                  <td className="px-4 py-4 text-slate-400">{route.last_applied_at ?? "never"}</td>
                  <td className="px-4 py-4 text-slate-400">{route.created_at}</td>
                  <td className="px-4 py-4">
                    <div className="flex flex-wrap gap-2">
                      {route.status === "pending" || route.status === "active" ? (
                        <Button
                          type="button"
                          variant="primary"
                          onClick={() => void handleRouteAction("apply", route.id)}
                          disabled={pendingAction !== null}
                        >
                          {pendingAction === "apply" ? "Applying..." : "Apply"}
                        </Button>
                      ) : null}
                      {route.status !== "disabled" && route.status !== "removed" ? (
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={() => void handleRouteAction("disable", route.id)}
                          disabled={pendingAction !== null}
                        >
                          {pendingAction === "disable" ? "Disabling..." : "Disable"}
                        </Button>
                      ) : null}
                      {route.status !== "removed" ? (
                        <Button
                          type="button"
                          variant="danger"
                          onClick={() => void handleRouteAction("remove", route.id)}
                          disabled={pendingAction !== null}
                        >
                          {pendingAction === "remove" ? "Removing..." : "Remove"}
                        </Button>
                      ) : null}
                      <a
                        href={route.local_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center justify-center rounded-xl border border-transparent bg-transparent px-4 py-2 text-sm font-medium text-slate-300 transition hover:border-slate-700 hover:bg-slate-900/70 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/70"
                      >
                        Open
                      </a>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )}
      </div>
    </Card>
  );
}
