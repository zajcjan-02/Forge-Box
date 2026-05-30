import Link from "next/link";

import { BackupJobActionButton } from "../../../components/backup-job-action-button";
import { BackupPolicyToggleButton } from "../../../components/backup-policy-toggle-button";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { getBackupPolicy, getBackupRuns, getDeployment } from "../../../lib/api";

type BackupPolicyDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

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

export default async function BackupPolicyDetailPage({ params }: BackupPolicyDetailPageProps) {
  const { id } = await params;
  const policy = await getBackupPolicy(id);

  if (!policy) {
    return (
      <div className="space-y-4">
        <ErrorState title="Backup policy not found." message="The requested backup policy could not be loaded." />
        <Link href="/backup-policies" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to backup policies
        </Link>
      </div>
    );
  }

  const [deployment, runs] = await Promise.all([
    getDeployment(policy.deployment_id),
    getBackupRuns({ policyId: policy.id, limit: 50 }),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={policy.name}
        description="Backup policy fields, allowed scopes, recent runs, and manual backup controls."
        actions={
          <Link href="/backup-policies" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to backup policies
          </Link>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card title="Overview" description="Linked deployment, target type, timestamps, and current enablement state.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Policy ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{policy.id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Policy:</span>
                <StatusBadge status={policy.enabled ? "active" : "disabled"} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Deployment</dt>
              <dd className="mt-1 text-sm text-slate-200">
                {deployment ? (
                  <Link href={`/deployments/${deployment.id}`} className="text-sky-300 hover:text-sky-200">
                    {deployment.name}
                  </Link>
                ) : (
                  policy.deployment_id
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Target type</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{policy.target_type}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Created</dt>
              <dd className="mt-1 text-sm text-slate-300">{policy.created_at}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Updated</dt>
              <dd className="mt-1 text-sm text-slate-300">{policy.updated_at}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Controls" description="Run a manual backup now and toggle policy enablement without editing raw paths.">
          <div className="space-y-4">
            <BackupJobActionButton
              label="Run manual backup"
              requestPath={`/api/backup-policies/${policy.id}/runs`}
              variant="primary"
              successMessage="Manual backup queued."
            />
            <BackupPolicyToggleButton policyId={policy.id} enabled={policy.enabled} />
          </div>
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
        <Card title="Scopes" description="Only trusted ForgeBox deployment scopes are allowed in Stage 11D.">
          <div className="flex flex-wrap gap-2">
            {policy.scopes.map((scope) => (
              <span
                key={scope}
                className="rounded-full border border-slate-700 bg-slate-950/60 px-3 py-1 text-xs text-slate-300"
              >
                {scope}
              </span>
            ))}
          </div>
        </Card>
        <Card title="Target" description="Local agent storage metadata for this policy.">
          <p className="text-sm text-slate-300">Target type: {policy.target_type}</p>
          <p className="mt-2 text-sm text-slate-400">Configured backup root: {String(policy.target_config.backup_root ?? "default")}</p>
        </Card>
      </div>
      {runs.length === 0 ? (
        <EmptyState
          title="No backup runs yet."
          description="Use the manual backup control above to queue the first run for this policy."
        />
      ) : (
        <Card title="Runs" description="Recent backup runs linked to this policy.">
          <DataTable aria-label="Policy backup runs">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Run</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Completed</th>
                <th className="px-4 py-3 font-medium">Artifact size</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {runs.map((run) => (
                <tr key={run.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <Link href={`/backup-runs/${run.id}`} className="font-medium text-white hover:text-sky-300">
                      {run.artifact_name}
                    </Link>
                  </td>
                  <td className="px-4 py-4">
                    <StatusBadge status={run.status} />
                  </td>
                  <td className="px-4 py-4 text-slate-400">{run.created_at}</td>
                  <td className="px-4 py-4 text-slate-400">{run.completed_at ?? "not completed"}</td>
                  <td className="px-4 py-4 text-slate-400">{formatBytes(run.size_bytes)}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
