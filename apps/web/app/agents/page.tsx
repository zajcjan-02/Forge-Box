import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getAgents } from "../../lib/api";

export default async function AgentsPage() {
  const agents = await getAgents();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Agents"
        description="Registered agents, their current state, linked nodes, and most recent activity."
      />
      {agents.length === 0 ? (
        <EmptyState title="No agents registered yet." description="Agents will appear here after successful registration." />
      ) : (
        <Card title="Agent Inventory" description="Version and heartbeat status for each registered agent.">
          <DataTable aria-label="Agents">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Version</th>
                <th className="px-4 py-3 font-medium">Node</th>
                <th className="px-4 py-3 font-medium">Registered</th>
                <th className="px-4 py-3 font-medium">Last seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {agents.map((agent) => (
                <tr key={agent.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <Link href={`/agents/${agent.id}`} className="font-medium text-white hover:text-sky-300">
                      {agent.name}
                    </Link>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-3">
                      <span className="text-slate-400">Status:</span>
                      <StatusBadge status={agent.status} />
                    </div>
                  </td>
                  <td className="px-4 py-4 font-mono text-xs text-slate-300">{`Version: ${agent.version}`}</td>
                  <td className="px-4 py-4 text-slate-300">{`Node: ${agent.node_name ?? agent.node_id}`}</td>
                  <td className="px-4 py-4 text-slate-400">{agent.registered_at}</td>
                  <td className="px-4 py-4 text-slate-400">{agent.last_seen_at ?? "never"}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
