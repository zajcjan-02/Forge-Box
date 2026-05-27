import Link from "next/link";

import { DeploymentGatewayRoutes } from "../../../components/deployment-gateway-routes";
import { PageHeader } from "../../../components/layout/PageHeader";
import {
  RuntimeActionButtons,
  type RuntimeActionButtonConfig,
} from "../../../components/runtime-action-buttons";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import { getDeployment, getDeploymentEvents, getDeploymentJobs, getGatewayRoutes } from "../../../lib/api";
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

  const [events, jobs, gatewayRoutes] = await Promise.all([
    getDeploymentEvents(id),
    getDeploymentJobs(id),
    getGatewayRoutes({ deploymentId: id }),
  ]);
  const actions: RuntimeActionButtonConfig[] = [];
  const templateId = typeof deployment.metadata?.template_id === "string" ? deployment.metadata.template_id : null;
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
          <Link href="/deployments" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to deployments
          </Link>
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
      <DeploymentGatewayRoutes
        deploymentId={deployment.id}
        deploymentName={deployment.name}
        initialRoutes={gatewayRoutes}
      />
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
