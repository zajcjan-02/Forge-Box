import Link from "next/link";

import {
  RuntimeActionButtons,
  type RuntimeActionButtonConfig,
} from "../../../components/runtime-action-buttons";
import { getDeployment, getDeploymentEvents, getDeploymentJobs } from "../../../lib/api";
import { formatJsonForDisplay, sanitizeTextForDisplay } from "../../../lib/safe-display";

type DeploymentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

const STOPPABLE_STATUSES = new Set(["pending", "deploying", "running", "failed", "unknown"]);
const REMOVABLE_STATUSES = new Set(["pending", "deploying", "running", "stopped", "failed", "unknown"]);

export default async function DeploymentDetailPage({ params }: DeploymentDetailPageProps) {
  const { id } = await params;
  const deployment = await getDeployment(id);

  if (!deployment) {
    return (
      <main>
        <section>
          <h1>Deployment not found.</h1>
          <p>
            <Link href="/deployments">Back to deployments</Link>
          </p>
        </section>
      </main>
    );
  }

  const [events, jobs] = await Promise.all([
    getDeploymentEvents(id),
    getDeploymentJobs(id),
  ]);
  const actions: RuntimeActionButtonConfig[] = [];

  if (STOPPABLE_STATUSES.has(deployment.status)) {
    actions.push({
      action: "stop" as const,
      label: "Stop smoke app",
      successTarget: "deployment" as const,
    });
  }

  if (REMOVABLE_STATUSES.has(deployment.status)) {
    actions.push({
      action: "remove" as const,
      label: "Remove smoke app",
      successTarget: "deployment" as const,
    });
  }

  return (
    <main>
      <section>
        <p>
          <Link href="/deployments">Back to deployments</Link>
        </p>
        <h1>{deployment.name}</h1>
        <h2>Overview</h2>
        <p>Deployment ID: {deployment.id}</p>
        <p>Name: {deployment.name}</p>
        <p>Status: {deployment.status}</p>
        <p>Runtime: {deployment.runtime}</p>
        <p>
          Agent: <Link href={`/agents/${deployment.agent_id}`}>{deployment.agent_id}</Link>
        </p>
        <p>
          Node: <Link href={`/nodes/${deployment.node_id}`}>{deployment.node_id}</Link>
        </p>
        <p>Runtime deployment ID: {deployment.runtime_deployment_id ?? "unknown"}</p>
        <p>Working directory: {deployment.working_directory ?? "unknown"}</p>
        <p>Created at: {deployment.created_at}</p>
        <p>Updated at: {deployment.updated_at}</p>
        <p>Last seen at: {deployment.last_seen_at ?? "never"}</p>
        <p>Removed at: {deployment.removed_at ?? "not removed"}</p>

        <h2>Runtime metadata</h2>
        <pre>{formatJsonForDisplay(deployment.metadata)}</pre>

        <h2>Linked jobs</h2>
        {jobs.length === 0 ? (
          <p>No linked jobs recorded.</p>
        ) : (
          jobs.map((job) => (
            <article key={job.id}>
              <p>
                <Link href={`/jobs/${job.id}`}>{job.type}</Link>
              </p>
              <p>Status: {job.status}</p>
              <p>Created at: {job.created_at}</p>
              <p>Completed at: {job.completed_at ?? "not completed"}</p>
            </article>
          ))
        )}

        <h2>Events</h2>
        {events.length === 0 ? (
          <p>No events recorded.</p>
        ) : (
          events.map((event) => (
            <article key={event.id}>
              <p>Level: {event.level}</p>
              <p>Event type: {event.event_type}</p>
              <p>Message: {sanitizeTextForDisplay(event.message)}</p>
              <p>Created at: {event.created_at}</p>
            </article>
          ))
        )}

        <h2>Actions</h2>
        {actions.length === 0 ? (
          <p>No actions available for the current deployment state.</p>
        ) : (
          <RuntimeActionButtons agentId={deployment.agent_id} actions={actions} />
        )}
      </section>
    </main>
  );
}
