import Link from "next/link";

import { getAgent } from "../../../lib/api";

type AgentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


export default async function AgentDetailPage({ params }: AgentDetailPageProps) {
  const { id } = await params;
  const agent = await getAgent(id);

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
      </section>
    </main>
  );
}
