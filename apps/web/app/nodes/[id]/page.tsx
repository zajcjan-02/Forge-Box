import Link from "next/link";

import { getLatestNodeMetrics, getNode, getRecentNodeMetrics } from "../../../lib/api";

type NodeDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


function formatPercent(value: number): string {
  return Number.isInteger(value) ? `${value}%` : `${value}%`;
}


function formatUptime(value: number | null): string {
  return value === null ? "Unavailable" : `${value} seconds`;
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

  const [metrics, recentMetrics] = await Promise.all([
    getLatestNodeMetrics(id),
    getRecentNodeMetrics(id, 10),
  ]);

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
        <p>Uptime</p>
        <p>{metrics ? formatUptime(metrics.uptime_seconds) : "Unavailable"}</p>
        <p>Last collected</p>
        {metrics ? (
          <p>{metrics.collected_at}</p>
        ) : (
          <p>No metrics collected yet.</p>
        )}
        {recentMetrics.length > 0 ? (
          <>
            <h2>Recent Metrics</h2>
            <table aria-label="Recent Metrics">
              <thead>
                <tr>
                  <th>Collected At</th>
                  <th>CPU</th>
                  <th>Memory</th>
                  <th>Disk</th>
                </tr>
              </thead>
              <tbody>
                {recentMetrics.map((snapshot) => (
                  <tr key={snapshot.id}>
                    <td>{snapshot.collected_at}</td>
                    <td>{formatPercent(snapshot.cpu_percent)}</td>
                    <td>{formatPercent(snapshot.memory_percent)}</td>
                    <td>{formatPercent(snapshot.disk_percent)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : null}
      </section>
    </main>
  );
}
