import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getAgents, getBackupRuns, getDeployments, getRestoreRuns } from "../../lib/api";

export default async function RestoreRunsPage() {
  const [runs, backupRuns, deployments, agents] = await Promise.all([
    getRestoreRuns({ limit: 50 }),
    getBackupRuns({ limit: 200 }),
    getDeployments({ limit: 200 }),
    getAgents(),
  ]);
  const backupRunsById = new Map(backupRuns.map((run) => [run.id, run]));
  const deploymentsById = new Map(deployments.map((deployment) => [deployment.id, deployment]));
  const agentsById = new Map(agents.map((agent) => [agent.id, agent]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Restore Runs"
        description="Queued and completed restore-as-new runs, with links back to the backup source and restored deployment targets."
        actions={
          <Link href="/backup-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Browse backup runs
          </Link>
        }
      />
      {runs.length === 0 ? (
        <EmptyState
          title="No restore runs yet."
          description="Open an eligible backup run to queue the first restore as a new deployment."
        />
      ) : (
        <Card title="Runs" description="Tracked restore execution, target deployment names, and source backup records.">
          <DataTable aria-label="Restore runs">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Restore</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Backup Run</th>
                <th className="px-4 py-3 font-medium">Source Deployment</th>
                <th className="px-4 py-3 font-medium">Target Agent</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Completed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {runs.map((run) => {
                const backupRun = backupRunsById.get(run.backup_run_id);
                const sourceDeployment = deploymentsById.get(run.source_deployment_id);
                const targetAgent = agentsById.get(run.target_agent_id);

                return (
                  <tr key={run.id} className="hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <div className="space-y-1">
                        <Link href={`/restore-runs/${run.id}`} className="font-medium text-white hover:text-sky-300">
                          {run.new_deployment_name}
                        </Link>
                        <p className="font-mono text-xs text-slate-500">{run.id}</p>
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={run.status} />
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      <Link href={`/backup-runs/${run.backup_run_id}`} className="hover:text-sky-300">
                        {backupRun?.artifact_name ?? run.backup_run_id}
                      </Link>
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      <Link href={`/deployments/${run.source_deployment_id}`} className="hover:text-sky-300">
                        {sourceDeployment?.name ?? run.source_deployment_id}
                      </Link>
                    </td>
                    <td className="px-4 py-4 text-slate-300">{targetAgent?.name ?? run.target_agent_id}</td>
                    <td className="px-4 py-4 text-slate-400">{run.created_at}</td>
                    <td className="px-4 py-4 text-slate-400">{run.completed_at ?? "not completed"}</td>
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
