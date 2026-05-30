import Link from "next/link";

import { BackupPolicyCreateForm } from "../../components/backup-policy-create-form";
import { PageHeader } from "../../components/layout/PageHeader";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getBackupPolicies, getDeployments } from "../../lib/api";

export default async function BackupPoliciesPage() {
  const [policies, deployments] = await Promise.all([
    getBackupPolicies({ limit: 50 }),
    getDeployments({ limit: 50 }),
  ]);
  const deploymentsById = new Map(deployments.map((deployment) => [deployment.id, deployment]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Backup Policies"
        description="Create and manage local-agent backup policies for ForgeBox deployments."
        actions={
          <Link href="/backup-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            View backup runs
          </Link>
        }
      />
      <Card
        title="Create Backup Policy"
        description="Target type is fixed to local agent filesystem. Arbitrary target paths are not accepted in Stage 11D."
      >
        {deployments.length === 0 ? (
          <EmptyState
            title="No deployments available."
            description="Create a deployment first, then attach a backup policy to it."
          />
        ) : (
          <BackupPolicyCreateForm
            deployments={deployments.map((deployment) => ({
              id: deployment.id,
              name: deployment.name,
              status: deployment.status,
            }))}
          />
        )}
      </Card>
      {policies.length === 0 ? (
        <EmptyState
          title="No backup policies yet."
          description="Create a policy above to enable manual backups and verification flows."
        />
      ) : (
        <Card title="Policies" description="Configured backup scope, deployment target, and enablement state.">
          <DataTable aria-label="Backup policies">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Deployment</th>
                <th className="px-4 py-3 font-medium">Target type</th>
                <th className="px-4 py-3 font-medium">Enabled</th>
                <th className="px-4 py-3 font-medium">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {policies.map((policy) => {
                const deployment = deploymentsById.get(policy.deployment_id);

                return (
                  <tr key={policy.id} className="hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <Link href={`/backup-policies/${policy.id}`} className="font-medium text-white hover:text-sky-300">
                        {policy.name}
                      </Link>
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      {deployment ? (
                        <Link href={`/deployments/${deployment.id}`} className="hover:text-sky-300">
                          {deployment.name}
                        </Link>
                      ) : (
                        policy.deployment_id
                      )}
                    </td>
                    <td className="px-4 py-4 font-mono text-xs text-slate-300">{policy.target_type}</td>
                    <td className="px-4 py-4 text-slate-300">{policy.enabled ? "enabled" : "disabled"}</td>
                    <td className="px-4 py-4 text-slate-400">{policy.created_at}</td>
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
