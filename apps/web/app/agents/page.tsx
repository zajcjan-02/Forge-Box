import Link from "next/link";

import { getAgents } from "../../lib/api";

export default async function AgentsPage() {
  const agents = await getAgents();

  return (
    <main>
      <section>
        <h1>Agents</h1>
        {agents.length === 0 ? (
          <p>No agents found.</p>
        ) : (
          agents.map((agent) => (
            <article key={agent.id}>
              <h2>
                <Link href={`/agents/${agent.id}`}>{agent.name}</Link>
              </h2>
              <p>Status: {agent.status}</p>
              <p>Version: {agent.version}</p>
              <p>Node: {agent.node_name ?? agent.node_id}</p>
              <p>Last seen: {agent.last_seen_at ?? "never"}</p>
            </article>
          ))
        )}
      </section>
    </main>
  );
}
