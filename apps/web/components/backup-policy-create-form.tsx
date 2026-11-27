"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";

type DeploymentOption = {
  id: string;
  name: string;
  status: string;
};

type BackupPolicyCreateFormProps = {
  deployments: DeploymentOption[];
};

type BackupPolicyCreateResponse = {
  id?: string;
  error?: string;
};

export function BackupPolicyCreateForm({ deployments }: BackupPolicyCreateFormProps) {
  const router = useRouter();
  const sortedDeployments = useMemo(
    () => [...deployments].sort((left, right) => left.name.localeCompare(right.name)),
    [deployments],
  );
  const [deploymentId, setDeploymentId] = useState(sortedDeployments[0]?.id ?? "");
  const [name, setName] = useState("");
  const [includeMetadata, setIncludeMetadata] = useState(true);
  const [includeComposeDirectory, setIncludeComposeDirectory] = useState(true);
  const [includeNamedVolumes, setIncludeNamedVolumes] = useState(false);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [createdPolicyId, setCreatedPolicyId] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setErrorMessage(null);
    setCreatedPolicyId(null);

    const scopes = [
      includeMetadata ? "deployment_metadata" : null,
      includeComposeDirectory ? "deployment_compose_directory" : null,
      includeNamedVolumes ? "deployment_named_volumes" : null,
    ].filter((scope): scope is string => scope !== null);

    try {
      const response = await authenticatedFetch("/api/backup-policies", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          deploymentId,
          name,
          scopes,
        }),
      });
      const payload = await parseJsonResponse<BackupPolicyCreateResponse | null>(response);
      if (!response.ok) {
        setErrorMessage(
          extractAuthErrorMessage(payload, "Backup policy creation failed.", response.status),
        );
        return;
      }

      setCreatedPolicyId(payload?.id ?? null);
      setName("");
      router.refresh();
    } catch {
      setErrorMessage("Backup policy creation failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
        >
          {errorMessage}
        </div>
      ) : null}
      {createdPolicyId ? (
        <div
          role="status"
          className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
        >
          <p>Backup policy created.</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <Link href={`/backup-policies/${createdPolicyId}`} className="font-medium text-emerald-200 hover:text-white">
              View policy
            </Link>
          </div>
        </div>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        <label className="space-y-2 text-sm text-slate-300">
          <span className="block text-xs uppercase tracking-wide text-slate-500">Deployment</span>
          <select
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            value={deploymentId}
            onChange={(event) => setDeploymentId(event.target.value)}
            disabled={sortedDeployments.length === 0 || pending}
          >
            {sortedDeployments.map((deployment) => (
              <option key={deployment.id} value={deployment.id}>
                {`${deployment.name} (${deployment.status})`}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-2 text-sm text-slate-300">
          <span className="block text-xs uppercase tracking-wide text-slate-500">Policy name</span>
          <input
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="whoami-daily"
            disabled={pending}
          />
        </label>
      </div>
      <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
        <p className="text-xs uppercase tracking-wide text-slate-500">Target</p>
        <p className="mt-2 text-sm text-slate-300">Fixed to `local_agent_filesystem`. Arbitrary target paths are not accepted.</p>
      </div>
      <fieldset className="space-y-3 rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
        <legend className="px-1 text-xs uppercase tracking-wide text-slate-500">Scopes</legend>
        <label className="flex items-center gap-3 text-sm text-slate-200">
          <input
            type="checkbox"
            checked={includeMetadata}
            onChange={(event) => setIncludeMetadata(event.target.checked)}
            disabled={pending}
          />
          Deployment metadata
        </label>
        <label className="flex items-center gap-3 text-sm text-slate-200">
          <input
            type="checkbox"
            checked={includeComposeDirectory}
            onChange={(event) => setIncludeComposeDirectory(event.target.checked)}
            disabled={pending}
          />
          Deployment compose directory
        </label>
        <label className="flex items-center gap-3 text-sm text-slate-200">
          <input
            type="checkbox"
            checked={includeNamedVolumes}
            onChange={(event) => setIncludeNamedVolumes(event.target.checked)}
            disabled={pending}
          />
          Deployment named volumes
        </label>
      </fieldset>
      <Button type="submit" variant="primary" disabled={pending || sortedDeployments.length === 0}>
        {pending ? "Creating backup policy" : "Create backup policy"}
      </Button>
    </form>
  );
}
