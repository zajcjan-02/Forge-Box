import Link from "next/link";

import { RuntimeActionButtons } from "../../../components/runtime-action-buttons";
import { getAgent, getDeployments, getLatestRuntimeCapabilities } from "../../../lib/api";

type AgentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


export default async function AgentDetailPage({ params }: AgentDetailPageProps) {
  const { id } = await params;
  const [agent, deployments, latestCapabilities] = await Promise.all([
    getAgent(id),
    getDeployments({ agentId: id, limit: 10 }),
    getLatestRuntimeCapabilities(id),
  ]);

  if (!agent) {
    return (
      <main>
        <section>
          <h1>Agent not found.</h1>
          <p>
            <Link href="/agents">Back to agents</Link>
          </p>
        </section>
      </main>
    );
  }

  return (
    <main>
      <section>
        <p>
          <Link href="/agents">Back to agents</Link>
        </p>
        <h1>{agent.name}</h1>
        <p>Agent ID: {agent.id}</p>
        <p>Status: {agent.status}</p>
        <p>Version: {agent.version}</p>
        <p>
          Node: <Link href={`/nodes/${agent.node_id}`}>{agent.node_name ?? agent.node_id}</Link>
        </p>
        <p>Registered at: {agent.registered_at}</p>
        <p>Last seen: {agent.last_seen_at ?? "never"}</p>
        <h2>Runtime</h2>
        {latestCapabilities ? (
          <>
            <p>Last inspected at: {latestCapabilities.completed_at}</p>
            <p>Runtime: {latestCapabilities.capabilities.runtime}</p>
            <p>Docker available: {String(latestCapabilities.capabilities.docker_available)}</p>
            <p>Docker version: {latestCapabilities.capabilities.docker_version ?? "unavailable"}</p>
            <p>Compose available: {String(latestCapabilities.capabilities.compose_available)}</p>
            <p>Compose version: {latestCapabilities.capabilities.compose_version ?? "unavailable"}</p>
            <p>
              Can manage ForgeBox deployments:{" "}
              {String(latestCapabilities.capabilities.can_manage_forgebox_deployments)}
            </p>
          </>
        ) : (
          <p>No runtime inspection result yet.</p>
        )}
        <RuntimeActionButtons
          agentId={agent.id}
          actions={[
            {
              action: "inspect",
              label: "Inspect runtime capabilities",
              successTarget: "job",
            },
          ]}
        />
        <h2>Smoke App Actions</h2>
        <RuntimeActionButtons
          agentId={agent.id}
          actions={[
            {
              action: "deploy",
              label: "Deploy smoke app",
              successTarget: "deployment",
            },
            {
              action: "list",
              label: "List smoke deployments",
              successTarget: "job",
            },
            {
              action: "stop",
              label: "Stop smoke app",
              successTarget: "deployment",
            },
            {
              action: "remove",
              label: "Remove smoke app",
              successTarget: "deployment",
            },
          ]}
        />
        {deployments.length === 0 ? (
          <p>No smoke deployments recorded for this agent.</p>
        ) : (
          <>
            <h3>Recent Deployments</h3>
            {deployments.map((deployment) => (
              <article key={deployment.id}>
                <p>
                  <Link href={`/deployments/${deployment.id}`}>{deployment.name}</Link>
                </p>
                <p>Status: {deployment.status}</p>
                <p>Runtime: {deployment.runtime}</p>
              </article>
            ))}
          </>
        )}
      </section>
    </main>
  );
}
