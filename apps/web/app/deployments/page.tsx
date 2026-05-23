import Link from "next/link";

import { getDeployments } from "../../lib/api";

export default async function DeploymentsPage() {
  const deployments = await getDeployments({ limit: 50 });

  return (
    <main>
      <section>
        <p>
          <Link href="/">Back to home</Link>
        </p>
        <h1>Deployments</h1>
        {deployments.length === 0 ? (
          <p>No deployments yet.</p>
        ) : (
          <table aria-label="Deployments">
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th>Runtime</th>
                <th>Agent</th>
                <th>Node</th>
                <th>Created at</th>
                <th>Last seen</th>
                <th>Removed at</th>
              </tr>
            </thead>
            <tbody>
              {deployments.map((deployment) => (
                <tr key={deployment.id}>
                  <td>
                    <Link href={`/deployments/${deployment.id}`}>{deployment.name}</Link>
                  </td>
                  <td>{deployment.status}</td>
                  <td>{deployment.runtime}</td>
                  <td>
                    <Link href={`/agents/${deployment.agent_id}`}>{deployment.agent_id}</Link>
                  </td>
                  <td>
                    <Link href={`/nodes/${deployment.node_id}`}>{deployment.node_id}</Link>
                  </td>
                  <td>{deployment.created_at}</td>
                  <td>{deployment.last_seen_at ?? "never"}</td>
                  <td>{deployment.removed_at ?? "not removed"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
