import Link from "next/link";

import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { getLatestNodeMetrics, getNode, getRecentNodeMetrics } from "../../../lib/api";

type NodeDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


function formatPercent(value: number): string {
  return Number.isInteger(value) ? `${value}%` : `${value}%`;
}


function formatUptime(value: number | null): string {
  return value === null ? "Unavailable" : `${value} seconds`;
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

  const [metrics, recentMetrics] = await Promise.all([
    getLatestNodeMetrics(id),
    getRecentNodeMetrics(id, 10),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={node.name}
        description="Node runtime and metrics detail for the selected ForgeBox node."
        actions={
          <Link href="/nodes" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to nodes
          </Link>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]">
        <Card title="Overview" description="Identity and runtime information for this node.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Hostname</dt>
              <dd className="mt-1 text-sm text-slate-200">{`Hostname: ${node.hostname ?? "unknown"}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Status:</span>
                <StatusBadge status={node.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Role</dt>
              <dd className="mt-1 text-sm text-slate-200">{`Role: ${node.role}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Runtime: ${node.runtime ?? "unknown"}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Local</dt>
              <dd className="mt-1 text-sm text-slate-200">{node.is_local ? "Local: yes" : "Local: no"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Last seen</dt>
              <dd className="mt-1 text-sm text-slate-300">{node.last_seen_at ?? "never"}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Latest Metrics" description="Most recent metrics snapshot collected for this node.">
          <div className="space-y-4">
            {[
              { label: "CPU", value: metrics ? formatPercent(metrics.cpu_percent) : "Unavailable", percent: metrics?.cpu_percent ?? 0 },
              { label: "Memory", value: metrics ? formatPercent(metrics.memory_percent) : "Unavailable", percent: metrics?.memory_percent ?? 0 },
              { label: "Disk", value: metrics ? formatPercent(metrics.disk_percent) : "Unavailable", percent: metrics?.disk_percent ?? 0 },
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
                <p className="mt-1 text-sm text-slate-200">{formatUptime(metrics?.uptime_seconds ?? null)}</p>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide text-slate-500">Last collected</p>
                {metrics ? (
                  <p className="mt-1 text-sm text-slate-200">{metrics.collected_at}</p>
                ) : (
                  <p className="mt-1 text-sm text-slate-400">No metrics collected yet.</p>
                )}
              </div>
            </div>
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
          <EmptyState title="No metrics collected yet." description="Recent metric history will appear once snapshots are submitted." />
        )}
      </Card>
    </div>
  );
}
