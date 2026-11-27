import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getDeployments } from "../../lib/api";

export default async function DeploymentsPage() {
  const deployments = await getDeployments({ limit: 50 });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Deployments"
        description="Smoke deployment records, runtime state, linked infrastructure, and lifecycle timestamps."
      />
      {deployments.length === 0 ? (
        <EmptyState title="No deployments yet." description="Deploy the smoke app to create the first deployment record." />
      ) : (
        <Card title="Deployment Records" description="Tracked deployment state across agents and nodes.">
          <DataTable aria-label="Deployments">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Runtime</th>
                <th className="px-4 py-3 font-medium">Agent</th>
                <th className="px-4 py-3 font-medium">Node</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {deployments.map((deployment) => (
                <tr key={deployment.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <Link href={`/deployments/${deployment.id}`} className="font-medium text-white hover:text-sky-300">
                      {deployment.name}
                    </Link>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-3">
                      <span className="text-slate-400">Status:</span>
                      <StatusBadge status={deployment.status} />
                    </div>
                  </td>
                  <td className="px-4 py-4 font-mono text-xs text-slate-300">{deployment.runtime}</td>
                  <td className="px-4 py-4">
                    <Link href={`/agents/${deployment.agent_id}`} className="text-slate-300 hover:text-sky-300">
                      {deployment.agent_id}
                    </Link>
                  </td>
                  <td className="px-4 py-4">
                    <Link href={`/nodes/${deployment.node_id}`} className="text-slate-300 hover:text-sky-300">
                      {deployment.node_id}
                    </Link>
                  </td>
                  <td className="px-4 py-4 text-slate-400">{deployment.created_at}</td>
                  <td className="px-4 py-4 text-slate-400">{deployment.updated_at}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
