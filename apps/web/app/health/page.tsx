import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import {
  getAgents,
  getDeployments,
  getHealthSnapshots,
  getIncidents,
} from "../../lib/api";
import {
  buildHealthTargetHref,
  formatHealthTargetType,
  isProblemHealthStatus,
  summarizeHealthSnapshots,
} from "../../lib/health";

const ACTIVE_INCIDENT_STATUSES = new Set(["open", "acknowledged", "muted"]);

export default async function HealthPage() {
  const [snapshotsResult, incidentsResult, agents, deployments] = await Promise.all([
    getHealthSnapshots({ limit: 200 }),
    getIncidents({ limit: 50 }),
    getAgents(),
    getDeployments({ limit: 100 }),
  ]);

  const snapshots = snapshotsResult.data ?? [];
  const incidents = incidentsResult.data ?? [];
  const { latestSnapshots, counts } = summarizeHealthSnapshots(snapshots);
  const activeIncidents = incidents.filter((incident) => ACTIVE_INCIDENT_STATUSES.has(incident.status));
  const criticalIncidents = activeIncidents.filter((incident) => incident.severity === "critical");
  const recentIncidents = incidents.slice(0, 5);
  const staleAgents = agents.filter((agent) => agent.status === "stale");
  const unhealthyDeployments = latestSnapshots.filter(
    (snapshot) => snapshot.target_type === "deployment" && isProblemHealthStatus(snapshot.status),
  );
  const recentSnapshots = snapshots.slice(0, 8);

  let overallStatus = "unknown";
  if (criticalIncidents.length > 0 || counts.unhealthy > 0) {
    overallStatus = "unhealthy";
  } else if (counts.degraded > 0 || counts.stale > 0 || staleAgents.length > 0) {
    overallStatus = "degraded";
  } else if (latestSnapshots.length > 0 && counts.healthy > 0) {
    overallStatus = "healthy";
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health"
        description="Operational health dashboard for recent snapshots, active incidents, stale agents, and unhealthy managed deployments."
        actions={
          <>
            <Link href="/incidents" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Open incidents
            </Link>
            <Link href="/alert-rules" className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200">
              Manage alert rules
            </Link>
          </>
        }
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
        <Card className="xl:col-span-2">
          <div className="space-y-3">
            <p className="text-xs uppercase tracking-wide text-slate-500">Overall health</p>
            <div className="flex items-center gap-3">
              <StatusBadge status={overallStatus} />
              <span className="text-sm text-slate-300">{`${latestSnapshots.length} tracked targets`}</span>
            </div>
            <p className="text-sm text-slate-400">
              {criticalIncidents.length > 0
                ? "Critical incidents are active."
                : counts.unhealthy > 0
                  ? "At least one target is unhealthy."
                  : counts.degraded > 0 || counts.stale > 0
                    ? "Some targets are degraded or stale."
                    : latestSnapshots.length > 0
                      ? "Recent snapshots look healthy."
                      : "No recent health snapshots yet."}
            </p>
          </div>
        </Card>
        {[
          ["healthy", counts.healthy],
          ["degraded", counts.degraded],
          ["unhealthy", counts.unhealthy],
          ["stale", counts.stale],
        ].map(([label, value]) => (
          <Card key={label}>
            <div className="space-y-2">
              <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
              <p className="text-3xl font-semibold text-white">{value}</p>
            </div>
          </Card>
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card title="Active Critical Incidents" description="Critical incidents that still require operator attention.">
          {incidentsResult.error ? (
            <ErrorState title="Incidents could not be loaded." message={incidentsResult.error} />
          ) : criticalIncidents.length === 0 ? (
            <EmptyState title="No active critical incidents." description="Critical incidents will appear here when opened by health evaluation." />
          ) : (
            <div className="space-y-4">
              {criticalIncidents.map((incident) => (
                <article key={incident.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="space-y-2">
                      <Link href={`/incidents/${incident.id}`} className="font-medium text-white hover:text-sky-300">
                        {incident.title}
                      </Link>
                      <p className="text-sm text-slate-400">{incident.summary ?? "No summary recorded."}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <StatusBadge status={incident.severity} />
                      <StatusBadge status={incident.status} />
                    </div>
                  </div>
                  <p className="mt-3 text-xs text-slate-500">{`Last seen: ${incident.last_seen_at}`}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
        <Card title="Recent Incidents" description="Newest incidents across agents, deployments, nodes, backups, and restores.">
          {incidentsResult.error ? (
            <ErrorState title="Incidents could not be loaded." message={incidentsResult.error} />
          ) : recentIncidents.length === 0 ? (
            <EmptyState title="No incidents yet." description="Incidents will appear here after alert evaluation opens them." />
          ) : (
            <div className="space-y-4">
              {recentIncidents.map((incident) => {
                const targetHref = buildHealthTargetHref(incident.target_type, incident.target_id);
                return (
                  <article key={incident.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="space-y-2">
                        <Link href={`/incidents/${incident.id}`} className="font-medium text-white hover:text-sky-300">
                          {incident.title}
                        </Link>
                        <p className="text-sm text-slate-400">{incident.summary ?? "No summary recorded."}</p>
                        <p className="text-xs text-slate-500">
                          {targetHref ? (
                            <>
                              Target:{" "}
                              <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                                {formatHealthTargetType(incident.target_type)}
                              </Link>
                            </>
                          ) : (
                            `Target: ${formatHealthTargetType(incident.target_type)}`
                          )}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <StatusBadge status={incident.severity} />
                        <StatusBadge status={incident.status} />
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Stale Agents" description="Agents currently marked stale by the control plane.">
          {staleAgents.length === 0 ? (
            <EmptyState title="No stale agents." description="Agent heartbeats are within the configured threshold." />
          ) : (
            <div className="space-y-4">
              {staleAgents.map((agent) => (
                <article key={agent.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <Link href={`/agents/${agent.id}`} className="font-medium text-white hover:text-sky-300">
                      {agent.name}
                    </Link>
                    <StatusBadge status={agent.status} />
                  </div>
                  <p className="mt-3 text-sm text-slate-400">{`Last seen: ${agent.last_seen_at ?? "never"}`}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
        <Card title="Unhealthy Deployments" description="Latest deployment snapshots that are not healthy.">
          {unhealthyDeployments.length === 0 ? (
            <EmptyState title="No unhealthy deployments." description="Managed deployment snapshots currently look healthy." />
          ) : (
            <div className="space-y-4">
              {unhealthyDeployments.map((snapshot) => {
                const deployment = deployments.find((item) => item.id === snapshot.target_id);
                return (
                  <article key={snapshot.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                      <Link href={`/deployments/${snapshot.target_id}`} className="font-medium text-white hover:text-sky-300">
                        {deployment?.name ?? snapshot.target_id}
                      </Link>
                      <StatusBadge status={snapshot.status} />
                    </div>
                    <p className="mt-3 text-sm text-slate-400">{snapshot.summary ?? "No summary recorded."}</p>
                    <p className="mt-1 text-xs text-slate-500">{`Observed at: ${snapshot.observed_at}`}</p>
                  </article>
                );
              })}
            </div>
          )}
        </Card>
      </div>
      <Card title="Recent Health Snapshots" description="Newest-first snapshot feed across health targets.">
        {snapshotsResult.error ? (
          <ErrorState title="Health snapshots could not be loaded." message={snapshotsResult.error} />
        ) : recentSnapshots.length === 0 ? (
          <EmptyState title="No health snapshots yet." description="Snapshots will appear here after agents or the control plane report health." />
        ) : (
          <div className="space-y-4">
            {recentSnapshots.map((snapshot) => {
              const targetHref = buildHealthTargetHref(snapshot.target_type, snapshot.target_id);
              return (
                <article key={snapshot.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="space-y-2">
                      <p className="text-sm text-slate-200">
                        {targetHref ? (
                          <Link href={targetHref} className="font-medium text-white hover:text-sky-300">
                            {formatHealthTargetType(snapshot.target_type)}
                          </Link>
                        ) : (
                          formatHealthTargetType(snapshot.target_type)
                        )}
                      </p>
                      <p className="text-sm text-slate-400">{snapshot.summary ?? "No summary recorded."}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <StatusBadge status={snapshot.status} />
                      <StatusBadge status={snapshot.source} />
                    </div>
                  </div>
                  <p className="mt-3 text-xs text-slate-500">{`Observed at: ${snapshot.observed_at}`}</p>
                </article>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
