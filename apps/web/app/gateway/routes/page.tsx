import Link from "next/link";

import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { getDeployments, getGatewayHealth, getGatewayRoutes } from "../../../lib/api";

export default async function GatewayRoutesPage() {
  const [routes, deployments, health] = await Promise.all([
    getGatewayRoutes(),
    getDeployments({ limit: 200 }),
    getGatewayHealth(),
  ]);
  const deploymentsById = new Map(deployments.map((deployment) => [deployment.id, deployment]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Gateway"
        description="Local gateway route records, health, and deployment links for Stage 10 gateway management."
      />
      <div className="grid gap-6 xl:grid-cols-[0.75fr_1.25fr]">
        <Card title="Gateway Health" description="Health as reported by the backend wrapper around the local Caddy gateway.">
          {health.data ? (
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <span className="text-sm text-slate-400">Status:</span>
                <StatusBadge status={health.data.status} />
              </div>
              <p className="text-sm text-slate-300">{`Reachable: ${health.data.reachable ? "yes" : "no"}`}</p>
              {health.data.detail ? (
                <p className="text-sm leading-6 text-slate-400">{health.data.detail}</p>
              ) : (
                <p className="text-sm leading-6 text-slate-400">
                  The local gateway is responding and ready to serve applied routes.
                </p>
              )}
            </div>
          ) : (
            <ErrorState
              title="Gateway health unavailable."
              message={health.error ?? "The backend could not load the local gateway health state."}
            />
          )}
        </Card>
        {routes.length === 0 ? (
          <EmptyState
            title="No gateway routes yet."
            description="Create a route from a deployment detail page to expose a deployment through the local gateway."
          />
        ) : (
          <Card title="Gateway Routes" description="All known local gateway routes, including pending, active, disabled, and removed records.">
            <DataTable aria-label="Gateway route records">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Slug</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Deployment</th>
                  <th className="px-4 py-3 font-medium">Local URL</th>
                  <th className="px-4 py-3 font-medium">Created</th>
                  <th className="px-4 py-3 font-medium">Last applied</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {routes.map((route) => {
                  const deployment = deploymentsById.get(route.deployment_id);
                  return (
                    <tr key={route.id} className="hover:bg-slate-900/70">
                      <td className="px-4 py-4 font-medium text-white">{route.route_slug}</td>
                      <td className="px-4 py-4">
                        <StatusBadge status={route.status} />
                      </td>
                      <td className="px-4 py-4">
                        <Link
                          href={`/deployments/${route.deployment_id}`}
                          className="text-slate-300 hover:text-sky-300"
                        >
                          {deployment?.name ?? route.deployment_id}
                        </Link>
                      </td>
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
                      <td className="px-4 py-4 text-slate-400">{route.created_at}</td>
                      <td className="px-4 py-4 text-slate-400">{route.last_applied_at ?? "never"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </DataTable>
          </Card>
        )}
      </div>
    </div>
  );
}
