import Link from "next/link";

import { BackupJobActionButton } from "../../../components/backup-job-action-button";
import { DeploymentGatewayRoutes } from "../../../components/deployment-gateway-routes";
import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { LatestHealthCard } from "../../../components/health/LatestHealthCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import {
  RuntimeActionButtons,
  type RuntimeActionButtonConfig,
} from "../../../components/runtime-action-buttons";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import {
  getBackupPolicies,
  getBackupRuns,
  getDeployment,
  getDeploymentEvents,
  getDeploymentJobs,
  getGatewayRoutes,
  getIncidents,
  getLatestTargetHealth,
} from "../../../lib/api";
import { buildActivityHref } from "../../../lib/audit";
import { sanitizeTextForDisplay } from "../../../lib/safe-display";

type DeploymentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

const STARTABLE_STATUSES = new Set(["stopped", "failed", "unknown"]);
const STOPPABLE_STATUSES = new Set(["running", "unknown"]);
const RESTARTABLE_STATUSES = new Set(["running", "unknown"]);
const LIFECYCLE_JOB_TYPES = new Set([
  "runtime.compose.refresh_deployment",
  "runtime.compose.start_deployment",
  "runtime.compose.stop_deployment",
  "runtime.compose.restart_deployment",
  "runtime.compose.remove_deployment",
]);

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

export default async function DeploymentDetailPage({ params }: DeploymentDetailPageProps) {
  const { id } = await params;
  const deployment = await getDeployment(id);

  if (!deployment) {
    return (
      <div className="space-y-4">
        <ErrorState title="Deployment not found." message="The requested deployment could not be loaded." />
        <Link href="/deployments" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to deployments
        </Link>
      </div>
    );
  }

  const [events, jobs, gatewayRoutes, backupPolicies, backupRuns] = await Promise.all([
    getDeploymentEvents(id),
    getDeploymentJobs(id),
    getGatewayRoutes({ deploymentId: id }),
    getBackupPolicies({ deploymentId: id, limit: 50 }),
    getBackupRuns({ deploymentId: id, limit: 10 }),
  ]);
  const [latestHealthResult, incidentsResult] = await Promise.all([
    getLatestTargetHealth("deployment", id),
    getIncidents({ targetType: "deployment", targetId: id, limit: 5 }),
  ]);
  const actions: RuntimeActionButtonConfig[] = [];
  const templateId = typeof deployment.metadata?.template_id === "string" ? deployment.metadata.template_id : null;
  const restoredFromBackupRunId = readMetadataString(deployment.metadata, "restored_from_backup_run_id");
  const restoredFromRestoreRunId = readMetadataString(deployment.metadata, "restored_from_restore_run_id");
  const volumeRestoreStatus = readMetadataString(deployment.metadata, "volume_restore_status");
  const volumeRestoreMessage = readMetadataString(deployment.metadata, "volume_restore_message");
  const lastLifecycleJob = jobs.find((job) => LIFECYCLE_JOB_TYPES.has(job.type));

  if (deployment.status !== "removed") {
    actions.push({
      action: "refresh",
      label: "Refresh status",
      requestPath: "/api/deployment-actions/refresh",
      requestBody: { deploymentId: deployment.id },
    });
  }

  if (STARTABLE_STATUSES.has(deployment.status)) {
    actions.push({
      action: "start",
      label: "Start",
      requestPath: "/api/deployment-actions/start",
      requestBody: { deploymentId: deployment.id },
    });
  }

  if (STOPPABLE_STATUSES.has(deployment.status)) {
    actions.push({
      action: "stop",
      label: "Stop",
      requestPath: "/api/deployment-actions/stop",
      requestBody: { deploymentId: deployment.id },
    });
  }

  if (RESTARTABLE_STATUSES.has(deployment.status)) {
    actions.push({
      action: "restart",
      label: "Restart",
      requestPath: "/api/deployment-actions/restart",
      requestBody: { deploymentId: deployment.id },
    });
  }

  if (deployment.status !== "removed") {
    actions.push({
      action: "remove",
      label: "Remove",
      requestPath: "/api/deployment-actions/remove",
      requestBody: { deploymentId: deployment.id },
    });
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={deployment.name}
        description="Deployment overview, lifecycle actions, linked jobs, runtime metadata, and event history for the current deployment record."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/deployments" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to deployments
            </Link>
            <Link
              href={buildActivityHref({ resourceType: "deployment", resourceId: deployment.id })}
              className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
            >
              Open activity
            </Link>
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <Card title="Overview" description="Current tracked state, lifecycle summary, and linked infrastructure records.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Deployment ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Deployment ID: ${deployment.id}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Status:</span>
                <StatusBadge status={deployment.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Name</dt>
              <dd className="mt-1 text-sm text-slate-200">{`Name: ${deployment.name}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Runtime: ${deployment.runtime}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Agent</dt>
              <dd className="mt-1 text-sm text-slate-200">
                Agent:{" "}
                <Link href={`/agents/${deployment.agent_id}`} className="text-sky-300 hover:text-sky-200">
                  {deployment.agent_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Node</dt>
              <dd className="mt-1 text-sm text-slate-200">
                Node:{" "}
                <Link href={`/nodes/${deployment.node_id}`} className="text-sky-300 hover:text-sky-200">
                  {deployment.node_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime deployment ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Runtime deployment ID: ${deployment.runtime_deployment_id ?? "unknown"}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Working directory</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Working directory: ${deployment.working_directory ?? "unknown"}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Created</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Created at: ${deployment.created_at}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Updated</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Updated at: ${deployment.updated_at}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Last seen</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Last seen at: ${deployment.last_seen_at ?? "never"}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Removed</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Removed at: ${deployment.removed_at ?? "not removed"}`}</dd>
            </div>
            {templateId ? (
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Template ID</dt>
                <dd className="mt-1 font-mono text-xs text-slate-300">{`Template ID: ${templateId}`}</dd>
              </div>
            ) : null}
            {lastLifecycleJob ? (
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Last lifecycle job</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  <Link href={`/jobs/${lastLifecycleJob.id}`} className="text-sky-300 hover:text-sky-200">
                    {lastLifecycleJob.type}
                  </Link>
                </dd>
              </div>
            ) : null}
          </dl>
        </Card>
        <Card title="Actions" description="Queue a safe lifecycle job for this ForgeBox-owned deployment and review the returned links.">
          <div className="space-y-4">
            {deployment.status === "removed" ? (
              <div className="rounded-2xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
                Removed deployments cannot be started unless redeploy is implemented later.
              </div>
            ) : null}
            {actions.length === 0 ? (
              <EmptyState title="No actions available for this deployment." />
            ) : (
              <RuntimeActionButtons actions={actions} />
            )}
          </div>
        </Card>
      </div>
      {restoredFromBackupRunId || restoredFromRestoreRunId ? (
        <Card
          title="Restore Provenance"
          description="This deployment was created from a backup restore flow and keeps the originating backup and restore run links."
        >
          <dl className="grid gap-4 sm:grid-cols-2">
            {restoredFromBackupRunId ? (
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Source backup run</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  <Link href={`/backup-runs/${restoredFromBackupRunId}`} className="text-sky-300 hover:text-sky-200">
                    {restoredFromBackupRunId}
                  </Link>
                </dd>
              </div>
            ) : null}
            {restoredFromRestoreRunId ? (
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Restore run</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  <Link href={`/restore-runs/${restoredFromRestoreRunId}`} className="text-sky-300 hover:text-sky-200">
                    {restoredFromRestoreRunId}
                  </Link>
                </dd>
              </div>
            ) : null}
            {volumeRestoreStatus ? (
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Volume restore status</dt>
                <dd className="mt-1 text-sm text-slate-300">{volumeRestoreStatus}</dd>
              </div>
            ) : null}
            {volumeRestoreMessage ? (
              <div className="sm:col-span-2">
                <dt className="text-xs uppercase tracking-wide text-slate-500">Volume restore notes</dt>
                <dd className="mt-1 text-sm text-slate-300">{sanitizeTextForDisplay(volumeRestoreMessage)}</dd>
              </div>
            ) : null}
          </dl>
        </Card>
      ) : null}
      <DeploymentGatewayRoutes
        deploymentId={deployment.id}
        deploymentName={deployment.name}
        initialRoutes={gatewayRoutes}
      />
      <div className="grid gap-6 xl:grid-cols-2">
        <LatestHealthCard
          title="Latest Health"
          description="Most recent health snapshot reported for this managed deployment."
          snapshot={latestHealthResult.data}
          error={latestHealthResult.error}
          emptyTitle="No deployment health snapshot yet."
          emptyDescription="Deployment health appears here after the agent reports managed deployment status."
        />
        <IncidentSummaryCard
          title="Related Incidents"
          description="Incidents scoped to this deployment."
          incidents={incidentsResult.data ?? []}
          error={incidentsResult.error}
          emptyTitle="No deployment incidents."
          emptyDescription="Deployment incidents will appear here when alert evaluation opens them."
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card
          title="Backups"
          description="Backup policies linked to this deployment, with direct manual run controls and safe local-agent storage only."
        >
          {backupPolicies.length === 0 ? (
            <EmptyState
              title="No backup policies configured."
              description={
                <>
                  Create a policy from{" "}
                  <Link href="/backup-policies" className="text-sky-300 hover:text-sky-200">
                    Backup Policies
                  </Link>{" "}
                  to enable manual backups for this deployment.
                </>
              }
            />
          ) : (
            <DataTable aria-label="Deployment backup policies">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Policy</th>
                  <th className="px-4 py-3 font-medium">Scopes</th>
                  <th className="px-4 py-3 font-medium">Enabled</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {backupPolicies.map((policy) => (
                  <tr key={policy.id} className="hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <div className="space-y-1">
                        <Link href={`/backup-policies/${policy.id}`} className="font-medium text-white hover:text-sky-300">
                          {policy.name}
                        </Link>
                        <p className="font-mono text-xs text-slate-500">{policy.target_type}</p>
                      </div>
                    </td>
                    <td className="px-4 py-4 text-slate-300">
                      <div className="flex flex-wrap gap-2">
                        {policy.scopes.map((scope) => (
                          <span
                            key={scope}
                            className="rounded-full border border-slate-700 bg-slate-950/60 px-2 py-1 text-xs text-slate-300"
                          >
                            {scope}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={policy.enabled ? "active" : "disabled"} />
                    </td>
                    <td className="px-4 py-4">
                      <BackupJobActionButton
                        label="Run manual backup"
                        requestPath={`/api/backup-policies/${policy.id}/runs`}
                        variant="secondary"
                        disabled={!policy.enabled}
                        successMessage="Manual backup queued."
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          )}
        </Card>
        <Card
          title="Recent Backup Runs"
          description="Recent backup execution and verification state for this deployment. Artifacts stay on the agent filesystem."
        >
          {backupRuns.length === 0 ? (
            <EmptyState
              title="No backup runs recorded."
              description="Queue a manual backup from one of the linked policies to create the first artifact."
            />
          ) : (
            <div className="space-y-4">
              {backupRuns.map((run) => (
                <article key={run.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div className="space-y-1">
                      <Link href={`/backup-runs/${run.id}`} className="font-medium text-white hover:text-sky-300">
                        {run.artifact_name}
                      </Link>
                      <p className="text-xs text-slate-500">{`Created at: ${run.created_at}`}</p>
                    </div>
                    <StatusBadge status={run.status} />
                  </div>
                  <dl className="mt-3 grid gap-3 sm:grid-cols-2">
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Artifact size</dt>
                      <dd className="mt-1 text-sm text-slate-300">{formatBytes(run.size_bytes)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs uppercase tracking-wide text-slate-500">Completed</dt>
                      <dd className="mt-1 text-sm text-slate-300">{run.completed_at ?? "not completed"}</dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
          )}
        </Card>
      </div>
      <Card title="Runtime Metadata" description="Sanitized runtime metadata stored for this deployment record.">
        <JsonBlock value={deployment.metadata} />
      </Card>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Linked Jobs" description="Jobs already linked to this deployment record.">
          {jobs.length === 0 ? (
            <EmptyState title="No linked jobs recorded." description="Linked jobs will appear here after runtime actions are queued." />
          ) : (
            <div className="space-y-4">
              {jobs.map((job) => (
                <article key={job.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <Link href={`/jobs/${job.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                      {job.type}
                    </Link>
                    <StatusBadge status={job.status} />
                  </div>
                  <p className="mt-3 text-sm text-slate-300">{`Created at: ${job.created_at}`}</p>
                  <p className="mt-1 text-sm text-slate-400">{`Completed at: ${job.completed_at ?? "not completed"}`}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
        <Card title="Events" description="Event history emitted for the deployment lifecycle.">
          {events.length === 0 ? (
            <EmptyState title="No events recorded." description="Deployment events will appear here once runtime activity is reported." />
          ) : (
            <div className="space-y-4">
              {events.map((event) => (
                <article key={event.id} className="relative rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex items-center gap-3">
                      <StatusBadge status={event.level} />
                      <p className="font-medium text-slate-100">{`Event type: ${event.event_type}`}</p>
                    </div>
                    <p className="font-mono text-xs text-slate-500">{`Created at: ${event.created_at}`}</p>
                  </div>
                  <p className="mt-3 text-sm leading-6 text-slate-300">{`Message: ${sanitizeTextForDisplay(event.message)}`}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
