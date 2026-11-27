import Link from "next/link";

import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { LatestHealthCard } from "../../../components/health/LatestHealthCard";
import { LocalNodeActionButtons } from "../../../components/local-node-action-buttons";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import {
  getIncidents,
  getLatestNodeMetrics,
  getLatestTargetHealth,
  getNode,
  getNodeHostInfo,
  getRecentNodeMetrics,
} from "../../../lib/api";

type NodeDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


function formatPercent(value: number): string {
  return `${Number(value.toFixed(2)).toString()}%`;
}


function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "Unknown";
  }

  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let unitIndex = 0;

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }

  return `${Number(size.toFixed(size >= 10 || unitIndex === 0 ? 0 : 1))} ${units[unitIndex]}`;
}


function formatBoolean(value: boolean | null | undefined): string {
  if (value === null || value === undefined) {
    return "Unknown";
  }

  return value ? "Yes" : "No";
}


function formatUptime(value: number | null): string {
  return value === null ? "Unavailable" : `${value} seconds`;
}


function formatValue(value: string | null | undefined, fallback = "Unknown"): string {
  return value && value.trim() ? value : fallback;
}


function formatSourceLabel(value: "local_control_plane" | "registered_agent" | "unknown"): string {
  if (value === "local_control_plane") {
    return "Local control plane";
  }
  if (value === "registered_agent") {
    return "Registered agent";
  }
  return "Unknown";
}


export default async function NodeDetailPage({ params }: NodeDetailPageProps) {
  const { id } = await params;
  const node = await getNode(id);

  if (!node) {
    return (
      <div className="space-y-4">
        <ErrorState title="Node not found." message="The requested node could not be loaded." />
        <Link href="/nodes" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to nodes
        </Link>
      </div>
    );
  }

  const [hostInfo, metrics, recentMetrics] = await Promise.all([
    getNodeHostInfo(id),
    getLatestNodeMetrics(id),
    getRecentNodeMetrics(id, 10),
  ]);
  const [latestHealthResult, incidentsResult] = await Promise.all([
    getLatestTargetHealth("node", id),
    getIncidents({ targetType: "node", targetId: id, limit: 5 }),
  ]);
  const localHostActions = node.is_local ? [{ action: "refresh-host-info" as const, label: "Refresh local host info" }] : [];
  const localMetricActions = node.is_local ? [{ action: "refresh-metrics" as const, label: "Refresh local metrics" }] : [];
  const hasRuntimeCapabilities = hostInfo !== null;

  return (
    <div className="space-y-6">
      <PageHeader
        title={node.name}
        description="Node identity, host and environment metadata, metrics state, and linked source details."
        actions={
          <Link href="/nodes" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to nodes
          </Link>
        }
      />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Overview" description="ForgeBox node identity and lifecycle state.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Node name</dt>
              <dd className="mt-1 text-sm text-slate-200">{node.name}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Status:</span>
                <StatusBadge status={node.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Node ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{node.id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Role</dt>
              <dd className="mt-1 text-sm text-slate-200">{node.role}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{formatValue(node.runtime)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Local</dt>
              <dd className="mt-1 text-sm text-slate-200">{node.is_local ? "Yes" : "No"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Last seen</dt>
              <dd className="mt-1 text-sm text-slate-300">{node.last_seen_at ?? "Never"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Created at</dt>
              <dd className="mt-1 text-sm text-slate-300">{node.created_at}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Host / Environment" description="Environment-reported host metadata collected for this node.">
          <div className="space-y-4">
            {localHostActions.length > 0 ? <LocalNodeActionButtons actions={localHostActions} /> : null}
            {hostInfo ? (
              <>
                <dl className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Host display name</dt>
                    <dd className="mt-1 text-sm text-slate-200">{hostInfo.host_display_name ?? "Not configured"}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Environment hostname</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.environment_hostname)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Container hostname</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.container_hostname, "Not detected")}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Environment type</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.environment_type)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Containerized</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatBoolean(hostInfo.is_containerized)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">OS</dt>
                    <dd className="mt-1 text-sm text-slate-200">
                      {hostInfo.os_name || hostInfo.os_version
                        ? `${formatValue(hostInfo.os_name)}${hostInfo.os_version ? ` (${hostInfo.os_version})` : ""}`
                        : "Unknown"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Kernel</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.kernel_version)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Architecture</dt>
                    <dd className="mt-1 text-sm text-slate-200">
                      {hostInfo.architecture || hostInfo.machine
                        ? `${formatValue(hostInfo.architecture)}${hostInfo.machine ? ` (${hostInfo.machine})` : ""}`
                        : "Unknown"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">CPU model</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.cpu_model)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">CPU cores</dt>
                    <dd className="mt-1 text-sm text-slate-200">
                      {hostInfo.cpu_physical_cores || hostInfo.cpu_logical_cores
                        ? `${hostInfo.cpu_physical_cores ?? "?"} physical / ${hostInfo.cpu_logical_cores ?? "?"} logical`
                        : "Unknown"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Memory total</dt>
                    <dd className="mt-1 text-sm text-slate-200">{formatBytes(hostInfo.memory_total_bytes)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Collected at</dt>
                    <dd className="mt-1 text-sm text-slate-200">{hostInfo.collected_at}</dd>
                  </div>
                </dl>
                {hostInfo.is_containerized ? (
                  <p className="rounded-2xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
                    This node is running inside a container. The environment hostname may be the container hostname, not the physical host.
                  </p>
                ) : null}
              </>
            ) : (
              <EmptyState
                title="Host info not collected yet."
                description="Refresh local host info or wait for an agent host info submission to populate this section."
              />
            )}
          </div>
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <LatestHealthCard
          title="Latest Health"
          description="Most recent health snapshot recorded for this node."
          snapshot={latestHealthResult.data}
          error={latestHealthResult.error}
          emptyTitle="No node health snapshot yet."
          emptyDescription="Node health appears here after a matching alert or snapshot source reports it."
        />
        <IncidentSummaryCard
          title="Related Incidents"
          description="Incidents scoped to this node."
          incidents={incidentsResult.data ?? []}
          error={incidentsResult.error}
          emptyTitle="No node incidents."
          emptyDescription="Node incidents will appear here when node health rules fire."
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Runtime Capabilities" description="Latest runtime capability information attached to this node.">
          {hasRuntimeCapabilities && hostInfo ? (
            <dl className="grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
                <dd className="mt-1 font-mono text-xs text-slate-300">{formatValue(hostInfo.runtime)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Docker available</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatBoolean(hostInfo.docker_available)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Docker version</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.docker_version, "Unavailable")}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Compose available</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatBoolean(hostInfo.compose_available)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Compose version</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatValue(hostInfo.compose_version, "Unavailable")}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Can manage ForgeBox deployments</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  {formatBoolean(hostInfo.can_manage_forgebox_deployments)}
                </dd>
              </div>
            </dl>
          ) : (
            <EmptyState
              title="Runtime capabilities not collected yet."
              description={
                node.source.managed_by_agent
                  ? "Run runtime inspect from the agent page to update capability information."
                  : "Refresh local host info to update capability information."
              }
            />
          )}
        </Card>
        <Card title="Latest Metrics" description="Most recent metrics snapshot collected for this node.">
          <div className="space-y-4">
            {localMetricActions.length > 0 ? <LocalNodeActionButtons actions={localMetricActions} /> : null}
            {metrics ? (
              <>
                {[
                  { label: "CPU", value: formatPercent(metrics.cpu_percent), percent: metrics.cpu_percent },
                  { label: "Memory", value: formatPercent(metrics.memory_percent), percent: metrics.memory_percent },
                  { label: "Disk", value: formatPercent(metrics.disk_percent), percent: metrics.disk_percent },
                ].map((metric) => (
                  <div key={metric.label} className="space-y-2">
                    <div className="flex items-center justify-between text-sm">
                      <span className="text-slate-300">{metric.label}</span>
                      <span className="text-slate-200">{metric.value}</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-800">
                      <div
                        className="h-2 rounded-full bg-sky-400/80"
                        style={{ width: `${Math.max(0, Math.min(metric.percent, 100))}%` }}
                      />
                    </div>
                  </div>
                ))}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <p className="text-xs uppercase tracking-wide text-slate-500">Uptime</p>
                    <p className="mt-1 text-sm text-slate-200">{formatUptime(metrics.uptime_seconds ?? null)}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wide text-slate-500">Last collected</p>
                    <p className="mt-1 text-sm text-slate-200">{metrics.collected_at}</p>
                  </div>
                </div>
              </>
            ) : (
              <EmptyState
                title="No metrics collected yet."
                description={
                  node.is_local
                    ? "Use Refresh local metrics to collect the first snapshot for this node."
                    : "Metrics are submitted by the agent."
                }
              />
            )}
            {!node.is_local ? (
              <p className="text-sm text-slate-400">
                {metrics
                  ? "Metrics are submitted by the agent."
                  : "Use the agent.collect_metrics_once job to request immediate metrics."}
              </p>
            ) : null}
          </div>
        </Card>
      </div>
      <Card title="Recent Metrics" description="Recent metric history already collected for this node.">
        {recentMetrics.length > 0 ? (
          <DataTable aria-label="Recent Metrics">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Collected At</th>
                <th className="px-4 py-3 font-medium">CPU</th>
                <th className="px-4 py-3 font-medium">Memory</th>
                <th className="px-4 py-3 font-medium">Disk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {recentMetrics.map((snapshot) => (
                <tr key={snapshot.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4 text-slate-300">{snapshot.collected_at}</td>
                  <td className="px-4 py-4 text-slate-300">{formatPercent(snapshot.cpu_percent)}</td>
                  <td className="px-4 py-4 text-slate-300">{formatPercent(snapshot.memory_percent)}</td>
                  <td className="px-4 py-4 text-slate-300">{formatPercent(snapshot.disk_percent)}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        ) : (
          <EmptyState
            title="No recent metric history yet."
            description="Recent metric history will appear once snapshots are submitted."
          />
        )}
      </Card>
      <Card title="Linked Agent / Source" description="How ForgeBox knows about this node and what telemetry has been collected.">
        <dl className="grid gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Source</dt>
            <dd className="mt-1 text-sm text-slate-200">{formatSourceLabel(node.source.source_type)}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Managed by agent</dt>
            <dd className="mt-1 text-sm text-slate-200">{node.source.managed_by_agent ? "Yes" : "No"}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Host info collected</dt>
            <dd className="mt-1 text-sm text-slate-200">{node.host_info_collected ? "Yes" : "No"}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Metrics collected</dt>
            <dd className="mt-1 text-sm text-slate-200">{node.metrics_collected ? "Yes" : "No"}</dd>
          </div>
          {node.source.managed_by_agent && node.source.agent_id ? (
            <>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Agent</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  <Link href={`/agents/${node.source.agent_id}`} className="text-sky-300 hover:text-sky-200">
                    {node.source.agent_name ?? node.source.agent_id}
                  </Link>
                </dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Agent status</dt>
                <dd className="mt-2">
                  <StatusBadge status={node.source.agent_status} />
                </dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Agent version</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatValue(node.source.agent_version)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Agent last seen</dt>
                <dd className="mt-1 text-sm text-slate-200">{node.source.agent_last_seen_at ?? "Never"}</dd>
              </div>
            </>
          ) : (
            <div className="sm:col-span-2">
              <p className="text-sm text-slate-400">
                {node.source.source_type === "unknown"
                  ? "No linked agent found."
                  : "Source: Local control plane"}
              </p>
            </div>
          )}
        </dl>
        {!node.source.managed_by_agent && node.source.source_type === "local_control_plane" ? (
          <p className="mt-4 text-sm text-slate-400">Managed by agent: No</p>
        ) : null}
        {!node.source.managed_by_agent && node.source.source_type === "unknown" ? (
          <p className="mt-4 text-sm text-slate-400">Source: Unknown</p>
        ) : null}
        {node.source.managed_by_agent && node.source.agent_status === "stale" ? (
          <p className="mt-4 text-sm text-amber-100">
            Agent status is stale because the last heartbeat is older than the configured threshold.
          </p>
        ) : null}
      </Card>
    </div>
  );
}
