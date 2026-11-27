import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getNodes } from "../../lib/api";

export default async function NodesPage() {
  const nodes = await getNodes();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nodes"
        description="Infrastructure nodes known to ForgeBox, including the local control plane and any registered workers."
      />
      {nodes.length === 0 ? (
        <EmptyState title="No nodes found." description="Nodes will appear here after ForgeBox initializes them." />
      ) : (
        <Card title="Node Inventory" description="Status, runtime, and last-seen information for each known node.">
          <DataTable aria-label="Nodes">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Runtime</th>
                <th className="px-4 py-3 font-medium">Local</th>
                <th className="px-4 py-3 font-medium">Last seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {nodes.map((node) => (
                <tr key={node.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <Link href={`/nodes/${node.id}`} className="font-medium text-white hover:text-sky-300">
                      {node.name}
                    </Link>
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-3">
                      <span className="text-slate-400">Status:</span>
                      <StatusBadge status={node.status} />
                    </div>
                  </td>
                  <td className="px-4 py-4 text-slate-300">{`Role: ${node.role}`}</td>
                  <td className="px-4 py-4 font-mono text-xs text-slate-300">{`Runtime: ${node.runtime ?? "unknown"}`}</td>
                  <td className="px-4 py-4 text-slate-300">{`Local: ${node.is_local ? "yes" : "no"}`}</td>
                  <td className="px-4 py-4 text-slate-400">{node.last_seen_at ?? "never"}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
