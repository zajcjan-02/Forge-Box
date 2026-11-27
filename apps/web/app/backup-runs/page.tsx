import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getBackupPolicies, getBackupRuns, getDeployments } from "../../lib/api";

function formatBytes(value: number | null): string {
  if (value === null) {
    return "unknown";
  }
  if (value < 1024) {
    return `${value} B`;
  }
  if (value < 1024 * 1024) {
    return `${(value / 1024).toFixed(1)} KB`;
  }
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

export default async function BackupRunsPage() {
  const [runs, policies, deployments] = await Promise.all([
    getBackupRuns({ limit: 50 }),
    getBackupPolicies({ limit: 200 }),
    getDeployments({ limit: 50 }),
  ]);
  const policiesById = new Map(policies.map((policy) => [policy.id, policy]));
  const deploymentsById = new Map(deployments.map((deployment) => [deployment.id, deployment]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Backup Runs"
        description="Manual backup history, artifact metadata, verification state, and linked jobs."
        actions={
          <Link href="/backup-policies" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Manage backup policies
          </Link>
        }
      />
      {runs.length === 0 ? (
        <EmptyState title="No backup runs yet." description="Queue a manual backup from a policy or deployment page." />
      ) : (
        <Card title="Runs" description="Tracked backup execution and verification status for ForgeBox deployments.">
          <DataTable aria-label="Backup runs">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Run</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Policy</th>
                <th className="px-4 py-3 font-medium">Deployment</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Started</th>
                <th className="px-4 py-3 font-medium">Completed</th>
                <th className="px-4 py-3 font-medium">Artifact size</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {runs.map((run) => {
                const policy = policiesById.get(run.policy_id);
                const deployment = deploymentsById.get(run.deployment_id);

                return (
                  <tr key={run.id} className="hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <Link href={`/backup-runs/${run.id}`} className="font-medium text-white hover:text-sky-300">
                        {run.artifact_name}
                      </Link>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={run.status} />
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      {policy ? (
                        <Link href={`/backup-policies/${policy.id}`} className="hover:text-sky-300">
                          {policy.name}
                        </Link>
                      ) : (
                        run.policy_id
                      )}
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      {deployment ? (
                        <Link href={`/deployments/${deployment.id}`} className="hover:text-sky-300">
                          {deployment.name}
                        </Link>
                      ) : (
                        run.deployment_id
                      )}
                    </td>
                    <td className="px-4 py-4 text-slate-400">{run.created_at}</td>
                    <td className="px-4 py-4 text-slate-400">{run.started_at ?? "not started"}</td>
                    <td className="px-4 py-4 text-slate-400">{run.completed_at ?? "not completed"}</td>
                    <td className="px-4 py-4 text-slate-400">{formatBytes(run.size_bytes)}</td>
                  </tr>
                );
              })}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
