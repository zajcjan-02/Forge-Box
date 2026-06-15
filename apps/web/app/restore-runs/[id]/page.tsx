import Link from "next/link";

import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import {
  getAgent,
  getBackupRun,
  getDeployment,
  getIncidents,
  getJob,
  getRestoreRun,
  getRestoreRunEvents,
} from "../../../lib/api";
import { buildActivityHref } from "../../../lib/audit";
import { sanitizeTextForDisplay } from "../../../lib/safe-display";

type RestoreRunDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

function formatRestoreMode(mode: string): string {
  if (mode === "restore_as_new_deployment") {
    return "restore as new deployment";
  }
  return mode;
}

export default async function RestoreRunDetailPage({ params }: RestoreRunDetailPageProps) {
  const { id } = await params;
  const run = await getRestoreRun(id);

  if (!run) {
    return (
      <div className="space-y-4">
        <ErrorState title="Restore run not found." message="The requested restore run could not be loaded." />
        <Link href="/restore-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to restore runs
        </Link>
      </div>
    );
  }

  const [events, backupRun, sourceDeployment, targetDeployment, linkedJob, targetAgent, incidentsResult] = await Promise.all([
    getRestoreRunEvents(id),
    getBackupRun(run.backup_run_id),
    getDeployment(run.source_deployment_id),
    run.target_deployment_id ? getDeployment(run.target_deployment_id) : Promise.resolve(null),
    run.job_id ? getJob(run.job_id) : Promise.resolve(null),
    getAgent(run.target_agent_id),
    getIncidents({ targetType: "restore_run", targetId: id, limit: 5 }),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Restore Run ${run.id}`}
        description="Restore status, source backup and deployment links, linked job state, and restore event history."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/restore-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to restore runs
            </Link>
            <Link
              href={buildActivityHref({ resourceType: "restore_run", resourceId: run.id })}
              className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
            >
              Open activity
            </Link>
            {run.status === "succeeded" && targetDeployment ? (
              <Link
                href={`/deployments/${targetDeployment.id}`}
                className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
              >
                Open restored deployment
              </Link>
            ) : null}
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <Card
          title="Overview"
          description="Restore mode, status transitions, backup source, and target deployment details for this restore run."
        >
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Run:</span>
                <StatusBadge status={run.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Mode</dt>
              <dd className="mt-1 text-sm text-slate-300">{formatRestoreMode(run.mode)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Backup run</dt>
              <dd className="mt-1 text-sm text-slate-200">
                <Link href={`/backup-runs/${run.backup_run_id}`} className="text-sky-300 hover:text-sky-200">
                  {backupRun?.artifact_name ?? run.backup_run_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Source deployment</dt>
              <dd className="mt-1 text-sm text-slate-200">
                <Link href={`/deployments/${run.source_deployment_id}`} className="text-sky-300 hover:text-sky-200">
                  {sourceDeployment?.name ?? run.source_deployment_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Target deployment</dt>
              <dd className="mt-1 text-sm text-slate-200">
                {targetDeployment ? (
                  <Link href={`/deployments/${targetDeployment.id}`} className="text-sky-300 hover:text-sky-200">
                    {targetDeployment.name}
                  </Link>
                ) : (
                  run.target_deployment_id ?? "not created yet"
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Target agent</dt>
              <dd className="mt-1 text-sm text-slate-200">
                <Link href={`/agents/${run.target_agent_id}`} className="text-sky-300 hover:text-sky-200">
                  {targetAgent?.name ?? run.target_agent_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">New deployment name</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{run.new_deployment_name}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Artifact</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{run.artifact_name}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Started</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.started_at ?? "not started"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Completed</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.completed_at ?? "not completed"}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Error</dt>
              <dd className="mt-1 text-sm text-slate-300">
                {run.error_message ? sanitizeTextForDisplay(run.error_message) : "none"}
              </dd>
            </div>
          </dl>
        </Card>
        <Card title="Linked Job" description="The queued restore job that drives the agent-side restore execution.">
          {linkedJob ? (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                <Link href={`/jobs/${linkedJob.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                  {linkedJob.type}
                </Link>
                <div className="mt-3 flex items-center gap-3">
                  <span className="text-sm text-slate-400">Status:</span>
                  <StatusBadge status={linkedJob.status} />
                </div>
                <p className="mt-3 text-sm text-slate-300">Created at: {linkedJob.created_at}</p>
                <p className="mt-1 text-sm text-slate-400">
                  Completed at: {linkedJob.completed_at ?? "not completed"}
                </p>
              </div>
            </div>
          ) : (
            <EmptyState title="No linked restore job recorded." />
          )}
        </Card>
      </div>
      <Card title="Metadata" description="Stored restore metadata, including sanitized runtime result summaries when available.">
        <JsonBlock value={run.metadata} />
      </Card>
      <IncidentSummaryCard
        title="Related Incidents"
        description="Incidents scoped to this restore run."
        incidents={incidentsResult.data ?? []}
        error={incidentsResult.error}
        emptyTitle="No restore-run incidents."
        emptyDescription="Restore failure incidents will appear here when the latest restore run matches an enabled rule."
      />
      <Card title="Events" description="Restore events in chronological order.">
        {events.length === 0 ? (
          <EmptyState
            title="No restore events recorded."
            description="Restore events will appear here after queueing or agent activity."
          />
        ) : (
          <div className="space-y-4">
            {events.map((event) => (
              <article key={event.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-3">
                    <StatusBadge status={event.level} />
                    <p className="font-medium text-slate-100">{event.event_type}</p>
                  </div>
                  <p className="font-mono text-xs text-slate-500">{event.created_at}</p>
                </div>
                <p className="mt-3 text-sm leading-6 text-slate-300">{sanitizeTextForDisplay(event.message)}</p>
              </article>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
