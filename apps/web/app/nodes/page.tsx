import Link from "next/link";

import { getNodes } from "../../lib/api";

export default async function NodesPage() {
  const nodes = await getNodes();

  return (
    <main>
      <section>
        <h1>Nodes</h1>
        {nodes.length === 0 ? (
          <p>No nodes found.</p>
        ) : (
          nodes.map((node) => (
            <article key={node.id}>
              <h2>
                <Link href={`/nodes/${node.id}`}>{node.name}</Link>
              </h2>
              <p>Status: {node.status}</p>
              <p>Role: {node.role}</p>
              <p>Runtime: {node.runtime ?? "unknown"}</p>
              <p>Local: {node.is_local ? "yes" : "no"}</p>
            </article>
          ))
        )}
      </section>
    </main>
  );
}

