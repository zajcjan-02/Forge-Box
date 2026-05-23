import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getJobs } from "../../lib/api";

export default async function JobsPage() {
  const jobs = await getJobs();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Jobs"
        description="Allowlisted job activity across agents, with exact technical job types preserved."
      />
      {jobs.length === 0 ? (
        <EmptyState title="No jobs yet." description="Queued and completed jobs will appear here." />
      ) : (
        <Card title="Job Queue History" description="Recent job execution status and linked infrastructure records.">
          <DataTable aria-label="Jobs">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Agent</th>
                <th className="px-4 py-3 font-medium">Node</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Completed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {jobs.map((job) => (
                <tr key={job.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <div className="space-y-1">
                      <Link href={`/jobs/${job.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                        {job.type}
                      </Link>
                      {job.deployment_id ? (
                        <p className="text-xs text-slate-500">
                          Deployment:{" "}
                          <Link href={`/deployments/${job.deployment_id}`} className="text-slate-400 hover:text-sky-300">
                            {job.deployment_id}
                          </Link>
                        </p>
                      ) : null}
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-3">
                      <span className="text-slate-400">Status:</span>
                      <StatusBadge status={job.status} />
                    </div>
                  </td>
                  <td className="px-4 py-4 text-slate-300">{`Agent: ${job.agent_name ?? job.agent_id}`}</td>
                  <td className="px-4 py-4 text-slate-300">{`Node: ${job.node_name ?? job.node_id}`}</td>
                  <td className="px-4 py-4 text-slate-400">{`Created at: ${job.created_at}`}</td>
                  <td className="px-4 py-4 text-slate-400">{`Completed at: ${job.completed_at ?? "not completed"}`}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
