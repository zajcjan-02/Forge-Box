import Link from "next/link";

import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import { getIncidents, getJob, getJobLogs } from "../../../lib/api";
import { buildActivityHref } from "../../../lib/audit";
import { sanitizeTextForDisplay } from "../../../lib/safe-display";

type JobDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


export default async function JobDetailPage({ params }: JobDetailPageProps) {
  const { id } = await params;
  const job = await getJob(id);

  if (!job) {
    return (
      <div className="space-y-4">
        <ErrorState title="Job not found." message="The requested job could not be loaded." />
        <Link href="/jobs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to jobs
        </Link>
      </div>
    );
  }

  const [logs, incidentsResult] = await Promise.all([
    getJobLogs(id),
    getIncidents({
      targetType: job.deployment_id ? "deployment" : "agent",
      targetId: job.deployment_id ?? job.agent_id,
      limit: 5,
    }),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Job ${job.id}`}
        description="Detailed view of payload, result, errors, and logs for a single allowlisted job."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/jobs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to jobs
            </Link>
            <Link
              href={buildActivityHref({ resourceType: "job", resourceId: job.id })}
              className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
            >
              Open activity
            </Link>
          </div>
        }
      />
      <Card title="Overview" description="Primary metadata and lifecycle timestamps for this job.">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Type</p>
            <p className="mt-1 font-mono text-xs text-sky-300">{`Type: ${job.type}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Status</p>
            <div className="mt-2 flex items-center gap-3">
              <span className="text-sm text-slate-400">Status:</span>
              <StatusBadge status={job.status} />
            </div>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Agent</p>
            <p className="mt-1 text-sm text-slate-200">
              Agent:{" "}
              <Link href={`/agents/${job.agent_id}`} className="text-sky-300 hover:text-sky-200">
                {job.agent_name ?? job.agent_id}
              </Link>
            </p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Node</p>
            <p className="mt-1 text-sm text-slate-200">
              Node:{" "}
              <Link href={`/nodes/${job.node_id}`} className="text-sky-300 hover:text-sky-200">
                {job.node_name ?? job.node_id}
              </Link>
            </p>
          </div>
          {job.deployment_id ? (
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">Deployment</p>
              <p className="mt-1 text-sm text-slate-200">
                Deployment:{" "}
                <Link href={`/deployments/${job.deployment_id}`} className="text-sky-300 hover:text-sky-200">
                  {job.deployment_id}
                </Link>
              </p>
            </div>
          ) : null}
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Created</p>
            <p className="mt-1 text-sm text-slate-300">{`Created at: ${job.created_at}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Updated</p>
            <p className="mt-1 text-sm text-slate-300">{`Updated at: ${job.updated_at}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Dispatched</p>
            <p className="mt-1 text-sm text-slate-300">{`Dispatched at: ${job.dispatched_at ?? "not dispatched"}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Started</p>
            <p className="mt-1 text-sm text-slate-300">{`Started at: ${job.started_at ?? "not started"}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Completed</p>
            <p className="mt-1 text-sm text-slate-300">{`Completed at: ${job.completed_at ?? "not completed"}`}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Cancelled</p>
            <p className="mt-1 text-sm text-slate-300">{`Cancelled at: ${job.cancelled_at ?? "not cancelled"}`}</p>
          </div>
        </div>
      </Card>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Payload" description="Sanitized payload JSON for this job.">
          <JsonBlock value={job.payload} />
        </Card>
        <Card title="Result" description="Sanitized result JSON returned by the agent.">
          <JsonBlock value={job.result} />
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
        <Card title="Error" description="Current terminal or in-flight error state for this job.">
          <p className="rounded-2xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-sm text-slate-200">
            {`Error: ${job.error_message ? sanitizeTextForDisplay(job.error_message) : "none"}`}
          </p>
        </Card>
        <Card title="Logs" description="Sanitized job log output recorded through the Stage 4 job log flow.">
          {logs.length === 0 ? (
            <p className="text-sm text-slate-400">No logs recorded.</p>
          ) : (
            <div className="space-y-3">
              {logs.map((log) => (
                <article key={log.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <p className="font-mono text-xs text-slate-500">{log.created_at}</p>
                    <StatusBadge status={log.level} />
                  </div>
                  <p className="mt-3 text-sm leading-6 text-slate-200">{sanitizeTextForDisplay(log.message)}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
      </div>
      <IncidentSummaryCard
        title="Related Operational Incidents"
        description={
          job.deployment_id
            ? "Incidents scoped to the deployment linked from this job."
            : "Incidents scoped to the agent that executed this job."
        }
        incidents={incidentsResult.data ?? []}
        error={incidentsResult.error}
        emptyTitle="No related incidents."
        emptyDescription="Related incidents will appear here when the linked deployment or agent has active or recent incident history."
      />
    </div>
  );
}
