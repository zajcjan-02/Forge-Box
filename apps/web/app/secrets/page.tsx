import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { getSecrets } from "../../lib/api";

export default async function SecretsPage() {
  const secrets = await getSecrets(100);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Secrets"
        description="Create and manage stored secret metadata for parameterized template deploys. Values are write-only and never rendered back to the UI."
        actions={
          <Link href="/secrets/new" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Create secret
          </Link>
        }
      />
      {secrets.length === 0 ? (
        <EmptyState
          title="No secrets yet."
          description={
            <>
              Create the first stored secret, then bind it from a template deploy form instead of pasting plaintext into the UI.
            </>
          }
        />
      ) : (
        <Card title="Stored Secrets" description="Only metadata is listed here. Plaintext values and encrypted payloads are never returned by the API.">
          <DataTable aria-label="Secrets">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Description</th>
                <th className="px-4 py-3 font-medium">Scope</th>
                <th className="px-4 py-3 font-medium">Created</th>
                <th className="px-4 py-3 font-medium">Last used</th>
                <th className="px-4 py-3 font-medium">Deleted status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {secrets.map((secret) => (
                <tr key={secret.id} className="hover:bg-slate-900/70">
                  <td className="px-4 py-4">
                    <Link href={`/secrets/${secret.id}`} className="font-medium text-white hover:text-sky-300">
                      {secret.name}
                    </Link>
                  </td>
                  <td className="px-4 py-4 text-slate-300">{secret.description ?? "Not provided"}</td>
                  <td className="px-4 py-4 text-slate-300">{secret.scope}</td>
                  <td className="px-4 py-4 text-slate-400">{secret.created_at}</td>
                  <td className="px-4 py-4 text-slate-400">{secret.last_used_at ?? "Not used yet"}</td>
                  <td className="px-4 py-4 text-slate-300">{secret.deleted_at ? "deleted" : "active"}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
