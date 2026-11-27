import Link from "next/link";

import { BackupJobActionButton } from "../../../components/backup-job-action-button";
import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import { RestoreAsNewForm } from "../../../components/restore-as-new-form";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import {
  getAgents,
  getBackupPolicy,
  getBackupRun,
  getBackupRunEvents,
  getDeployment,
  getIncidents,
  getJob,
} from "../../../lib/api";
import { buildActivityHref } from "../../../lib/audit";
import { sanitizeTextForDisplay } from "../../../lib/safe-display";

type BackupRunDetailPageProps = {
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

function readMetadataString(metadata: Record<string, unknown>, key: string): string | null {
  const value = metadata[key];
  return typeof value === "string" && value.trim() ? value : null;
}

function buildRestoreDeploymentName(sourceName: string | null | undefined): string {
  return sourceName ? `${sourceName}-restored` : "restored-deployment";
}

export default async function BackupRunDetailPage({ params }: BackupRunDetailPageProps) {
  const { id } = await params;
  const run = await getBackupRun(id);

  if (!run) {
    return (
      <div className="space-y-4">
        <ErrorState title="Backup run not found." message="The requested backup run could not be loaded." />
        <Link href="/backup-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to backup runs
        </Link>
      </div>
    );
  }

  const lastVerificationJobId = readMetadataString(run.metadata, "last_verification_job_id");
  const [events, policy, deployment, linkedJob, lastVerificationJob, agents, incidentsResult] = await Promise.all([
    getBackupRunEvents(id),
    getBackupPolicy(run.policy_id),
    getDeployment(run.deployment_id),
    run.job_id ? getJob(run.job_id) : Promise.resolve(null),
    lastVerificationJobId ? getJob(lastVerificationJobId) : Promise.resolve(null),
    getAgents(),
    getIncidents({ targetType: "backup_run", targetId: id, limit: 5 }),
  ]);
  const canVerify =
    run.artifact_path !== null &&
    !["queued", "running", "failed", "cancelled", "verifying"].includes(run.status);
  const canRestore =
    run.artifact_path !== null &&
    ["succeeded", "verified"].includes(run.status);
  const restoreAgents = agents.filter((agent) => agent.id === run.agent_id);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Backup Run ${run.id}`}
        description="Artifact metadata, verification state, linked jobs, and event history for a single backup run."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/backup-runs" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to backup runs
            </Link>
            <Link
              href={buildActivityHref({ resourceType: "backup_run", resourceId: run.id })}
              className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
            >
              Open activity
            </Link>
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <Card title="Overview" description="Current status, storage location, checksum, and linked infrastructure records.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Run:</span>
                <StatusBadge status={run.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Artifact</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{run.artifact_name}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Policy</dt>
              <dd className="mt-1 text-sm text-slate-200">
                {policy ? (
                  <Link href={`/backup-policies/${policy.id}`} className="text-sky-300 hover:text-sky-200">
                    {policy.name}
                  </Link>
                ) : (
                  run.policy_id
                )}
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
                  run.deployment_id
                )}
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Storage</dt>
              <dd className="mt-1 space-y-2">
                <p className="text-sm text-slate-200">Stored on agent filesystem</p>
                <p className="font-mono text-xs text-slate-400">{run.artifact_path ?? "Artifact path not yet recorded."}</p>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Checksum</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{run.checksum_sha256 ?? "not recorded"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Artifact size</dt>
              <dd className="mt-1 text-sm text-slate-300">{formatBytes(run.size_bytes)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Created</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.created_at}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Started</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.started_at ?? "not started"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Completed</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.completed_at ?? "not completed"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Error</dt>
              <dd className="mt-1 text-sm text-slate-300">{run.error_message ? sanitizeTextForDisplay(run.error_message) : "none"}</dd>
            </div>
          </dl>
        </Card>
        <div className="space-y-6">
          <Card title="Verify Artifact" description="Run a non-destructive verification job against the stored artifact.">
            {canVerify ? (
              <BackupJobActionButton
                label="Verify backup artifact"
                requestPath={`/api/backup-runs/${run.id}/verify`}
                variant="primary"
                successMessage="Backup verification queued."
              />
            ) : (
              <EmptyState
                title="Verification unavailable."
                description="A completed artifact path and checksum must exist before a verify job can be queued."
              />
            )}
          </Card>
          <Card
            title="Restore as New Deployment"
            description="Queue a restore that creates a separate deployment without overwriting the original backup source."
          >
            {canRestore ? (
              <RestoreAsNewForm
                backupRunId={run.id}
                agents={restoreAgents}
                defaultDeploymentName={buildRestoreDeploymentName(deployment?.name)}
              />
            ) : (
              <EmptyState
                title="Restore unavailable."
                description="Only succeeded or verified backup runs with a recorded artifact path can be restored."
              />
            )}
          </Card>
        </div>
      </div>
      <Card title="Linked Jobs" description="Primary create job and the most recent verification job for this run.">
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs uppercase tracking-wide text-slate-500">Create job</p>
            {linkedJob ? (
              <div className="mt-2 space-y-2">
                <Link href={`/jobs/${linkedJob.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                  {linkedJob.type}
                </Link>
                <div className="flex items-center gap-3">
                  <span className="text-sm text-slate-400">Status:</span>
                  <StatusBadge status={linkedJob.status} />
                </div>
              </div>
            ) : (
              <p className="mt-2 text-sm text-slate-400">No linked create job recorded.</p>
            )}
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
            <p className="text-xs uppercase tracking-wide text-slate-500">Latest verification job</p>
            {lastVerificationJob ? (
              <div className="mt-2 space-y-2">
                <Link href={`/jobs/${lastVerificationJob.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                  {lastVerificationJob.type}
                </Link>
                <div className="flex items-center gap-3">
                  <span className="text-sm text-slate-400">Status:</span>
                  <StatusBadge status={lastVerificationJob.status} />
                </div>
              </div>
            ) : (
              <p className="mt-2 text-sm text-slate-400">No verification job recorded yet.</p>
            )}
          </div>
        </div>
      </Card>
      <Card title="Metadata" description="Stored run metadata, including backup and verification summaries.">
        <JsonBlock value={run.metadata} />
      </Card>
      <IncidentSummaryCard
        title="Related Incidents"
        description="Incidents scoped to this backup run."
        incidents={incidentsResult.data ?? []}
        error={incidentsResult.error}
        emptyTitle="No backup-run incidents."
        emptyDescription="Backup failure incidents will appear here when the latest backup run matches an enabled rule."
      />
      <Card title="Events" description="Backup run events in chronological order.">
        {events.length === 0 ? (
          <EmptyState title="No backup events recorded." description="Backup events will appear here after queueing or agent activity." />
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
