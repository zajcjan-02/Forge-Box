import Link from "next/link";

import { getLatestNodeMetrics, getNode } from "../../../lib/api";

type NodeDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


function formatPercent(value: number): string {
  return Number.isInteger(value) ? `${value}%` : `${value}%`;
}


export default async function NodeDetailPage({ params }: NodeDetailPageProps) {
  const { id } = await params;
  const node = await getNode(id);

  if (!node) {
    return (
      <main>
        <section>
          <h1>Node not found.</h1>
          <p>
            <Link href="/nodes">Back to nodes</Link>
          </p>
        </section>
      </main>
    );
  }

  const metrics = await getLatestNodeMetrics(id);

  return (
    <main>
      <section>
        <p>
          <Link href="/nodes">Back to nodes</Link>
        </p>
        <h1>{node.name}</h1>
        <p>Hostname: {node.hostname ?? "unknown"}</p>
        <p>Status: {node.status}</p>
        <p>Role: {node.role}</p>
        <p>Runtime: {node.runtime ?? "unknown"}</p>
        <h2>Latest Metrics</h2>
        <p>CPU</p>
        <p>{metrics ? formatPercent(metrics.cpu_percent) : "Unavailable"}</p>
        <p>Memory</p>
        <p>{metrics ? formatPercent(metrics.memory_percent) : "Unavailable"}</p>
        <p>Disk</p>
        <p>{metrics ? formatPercent(metrics.disk_percent) : "Unavailable"}</p>
        {metrics ? (
          <p>Last collected: {metrics.collected_at}</p>
        ) : (
          <p>No metrics collected yet.</p>
        )}
      </section>
    </main>
  );
}
