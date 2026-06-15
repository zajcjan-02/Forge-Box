import Link from "next/link";

import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { LatestHealthCard } from "../../../components/health/LatestHealthCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import { RuntimeActionButtons } from "../../../components/runtime-action-buttons";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import {
  getAgent,
  getDeployments,
  getIncidents,
  getJobs,
  getLatestRuntimeCapabilities,
  getLatestTargetHealth,
} from "../../../lib/api";
import { buildActivityHref } from "../../../lib/audit";

type AgentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


export default async function AgentDetailPage({ params }: AgentDetailPageProps) {
  const { id } = await params;
  const [agent, deployments, latestCapabilities, recentJobs] = await Promise.all([
    getAgent(id),
    getDeployments({ agentId: id, limit: 10 }),
    getLatestRuntimeCapabilities(id),
    getJobs({ agentId: id, limit: 5 }),
  ]);

  if (!agent) {
    return (
      <div className="space-y-4">
        <ErrorState title="Agent not found." message="The requested agent could not be loaded." />
        <Link href="/agents" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to agents
        </Link>
      </div>
    );
  }

  const [latestHealthResult, incidentsResult] = await Promise.all([
    getLatestTargetHealth("agent", id),
    getIncidents({ targetType: "agent", targetId: id, limit: 5 }),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={agent.name}
        description="Registered agent overview, runtime capability state, existing action controls, and recent activity."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/agents" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to agents
            </Link>
            <Link
              href={buildActivityHref({ actorType: "agent", actorId: agent.id })}
              className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
            >
              Open activity
            </Link>
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card title="Overview" description="Identity, version, and node linkage for this agent.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Agent ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Agent ID: ${agent.id}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Status</dt>
              <dd className="mt-2 flex items-center gap-3">
                <span className="text-sm text-slate-400">Status:</span>
                <StatusBadge status={agent.status} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Version</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{`Version: ${agent.version}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Node</dt>
              <dd className="mt-1 text-sm text-slate-200">
                Node:{" "}
                <Link href={`/nodes/${agent.node_id}`} className="text-sky-300 hover:text-sky-200">
                  {agent.node_name ?? agent.node_id}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Registered</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Registered at: ${agent.registered_at}`}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Last seen</dt>
              <dd className="mt-1 text-sm text-slate-300">{`Last seen: ${agent.last_seen_at ?? "never"}`}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Runtime" description="Most recent runtime capability inspection for this agent.">
          {latestCapabilities ? (
            <dl className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <dt className="text-xs uppercase tracking-wide text-slate-500">Inspection time</dt>
                <dd className="mt-1 text-sm text-slate-200">{`Last inspected at: ${latestCapabilities.completed_at}`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
                <dd className="mt-1 font-mono text-xs text-slate-300">{`Runtime: ${latestCapabilities.capabilities.runtime}`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Docker available</dt>
                <dd className="mt-1 text-sm text-slate-200">{`Docker available: ${String(latestCapabilities.capabilities.docker_available)}`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Docker version</dt>
                <dd className="mt-1 text-sm text-slate-200">{`Docker version: ${latestCapabilities.capabilities.docker_version ?? "unavailable"}`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Compose available</dt>
                <dd className="mt-1 text-sm text-slate-200">{`Compose available: ${String(latestCapabilities.capabilities.compose_available)}`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Compose version</dt>
                <dd className="mt-1 text-sm text-slate-200">{`Compose version: ${latestCapabilities.capabilities.compose_version ?? "unavailable"}`}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs uppercase tracking-wide text-slate-500">Managed deployments</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  Can manage ForgeBox deployments: {String(latestCapabilities.capabilities.can_manage_forgebox_deployments)}
                </dd>
              </div>
            </dl>
          ) : (
            <EmptyState title="No runtime inspection result yet." description="Run the runtime inspection action to populate this section." />
          )}
        </Card>
      </div>
      <Card title="Actions" description="Existing Stage 5 runtime actions for capability inspection and smoke app lifecycle control.">
        <div className="space-y-6">
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-white">Runtime</h2>
            <RuntimeActionButtons
              actions={[
                {
                  action: "inspect",
                  label: "Inspect runtime capabilities",
                  requestPath: "/api/runtime-actions/inspect",
                  requestBody: { agentId: agent.id },
                },
              ]}
            />
          </div>
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-white">Smoke App Actions</h2>
            <RuntimeActionButtons
              actions={[
                {
                  action: "deploy",
                  label: "Deploy smoke app",
                  requestPath: "/api/runtime-actions/deploy",
                  requestBody: { agentId: agent.id },
                },
                {
                  action: "list",
                  label: "List smoke deployments",
                  requestPath: "/api/runtime-actions/list",
                  requestBody: { agentId: agent.id },
                },
                {
                  action: "stop",
                  label: "Stop smoke app",
                  requestPath: "/api/runtime-actions/stop",
                  requestBody: { agentId: agent.id },
                },
                {
                  action: "remove",
                  label: "Remove smoke app",
                  requestPath: "/api/runtime-actions/remove",
                  requestBody: { agentId: agent.id },
                },
              ]}
            />
          </div>
        </div>
      </Card>
      <div className="grid gap-6 xl:grid-cols-2">
        <LatestHealthCard
          title="Latest Health"
          description="Most recent health snapshot reported for this agent."
          snapshot={latestHealthResult.data}
          error={latestHealthResult.error}
          emptyTitle="No agent health snapshot yet."
          emptyDescription="Agent health will appear here after the health loop reports its first snapshot."
        />
        <IncidentSummaryCard
          title="Related Incidents"
          description="Incidents currently or previously scoped to this agent."
          incidents={incidentsResult.data ?? []}
          error={incidentsResult.error}
          emptyTitle="No agent incidents."
          emptyDescription="Agent incidents will appear here when a matching alert rule fires."
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Recent Jobs" description="Most recent jobs already recorded for this agent.">
          {recentJobs.length === 0 ? (
            <EmptyState title="No jobs yet." description="Recent jobs for this agent will appear here." />
          ) : (
            <div className="space-y-4">
              {recentJobs.map((job) => (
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
        <Card title="Recent Deployments" description="Smoke deployment records associated with this agent.">
          {deployments.length === 0 ? (
            <EmptyState title="No smoke deployments recorded for this agent." description="Deploy the smoke app to create a linked deployment record." />
          ) : (
            <div className="space-y-4">
              {deployments.map((deployment) => (
                <article key={deployment.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <Link href={`/deployments/${deployment.id}`} className="font-medium text-white hover:text-sky-300">
                      {deployment.name}
                    </Link>
                    <StatusBadge status={deployment.status} />
                  </div>
                  <p className="mt-3 font-mono text-xs text-slate-400">{`Runtime: ${deployment.runtime}`}</p>
                </article>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
