"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { useState } from "react";

import type { AgentRecord, RestoreRunJobResponse } from "../lib/api";
import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";

type RestoreAsNewFormProps = {
  backupRunId: string;
  agents: AgentRecord[];
  defaultDeploymentName: string;
};

const DEPLOYMENT_NAME_PATTERN = /^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/;

export function RestoreAsNewForm({
  backupRunId,
  agents,
  defaultDeploymentName,
}: RestoreAsNewFormProps) {
  const router = useRouter();
  const [agentId, setAgentId] = useState(agents[0]?.id ?? "");
  const [deploymentName, setDeploymentName] = useState(defaultDeploymentName);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<RestoreRunJobResponse | null>(null);

  if (agents.length === 0) {
    return (
      <EmptyState
        title="Restore target unavailable."
        description="Stage 12 restore only supports the source agent. Reconnect that agent, then return here to queue the restore."
      />
    );
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedAgentId = agentId.trim();
    const trimmedDeploymentName = deploymentName.trim();

    if (!trimmedAgentId) {
      setErrorMessage("An agent is required.");
      return;
    }

    if (!DEPLOYMENT_NAME_PATTERN.test(trimmedDeploymentName)) {
      setErrorMessage("Deployment name must use lowercase letters, numbers, and hyphens only.");
      return;
    }

    setPending(true);
    setErrorMessage(null);
    setResult(null);

    try {
      const response = await authenticatedFetch(`/api/backup-runs/${backupRunId}/restore-as-new`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          agentId: trimmedAgentId,
          newDeploymentName: trimmedDeploymentName,
        }),
      });
      const payload = await parseJsonResponse<
        | (RestoreRunJobResponse & { error?: string })
        | null
      >(response);

      if (!response.ok || !payload) {
        setErrorMessage(extractAuthErrorMessage(payload, "Restore request failed.", response.status));
        return;
      }

      setResult(payload);
      router.refresh();
    } catch {
      setErrorMessage("Restore request failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-4">
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
        >
          {errorMessage}
        </div>
      ) : null}
      {result ? (
        <div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-4 text-sm text-emerald-100">
          <p className="font-medium">Restore job queued.</p>
          <div className="mt-3 flex flex-wrap gap-4">
            <Link
              href={`/restore-runs/${result.restore_run.id}`}
              className="text-emerald-200 underline underline-offset-4"
            >
              Open restore run
            </Link>
            <Link href={`/jobs/${result.job.id}`} className="text-emerald-200 underline underline-offset-4">
              Open job
            </Link>
          </div>
        </div>
      ) : null}
      <div className="rounded-2xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
        This creates a new deployment. It will not overwrite the original deployment.
      </div>
      <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
        <div className="space-y-2">
          <label htmlFor="restore-agent-id" className="text-sm font-medium text-slate-200">
            Agent
          </label>
          <select
            id="restore-agent-id"
            value={agentId}
            onChange={(event) => setAgentId(event.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
          >
            {agents.map((agent) => (
              <option key={agent.id} value={agent.id}>
                {`${agent.name} (${agent.status})`}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-2">
          <p className="text-sm font-medium text-slate-200">Mode</p>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-sm text-slate-300">
            restore as new deployment
          </div>
        </div>
        <div className="space-y-2">
          <label htmlFor="restore-deployment-name" className="text-sm font-medium text-slate-200">
            New deployment name
          </label>
          <input
            id="restore-deployment-name"
            type="text"
            value={deploymentName}
            onChange={(event) => setDeploymentName(event.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
          />
        </div>
        <Button type="submit" variant="primary" disabled={pending}>
          {pending ? "Queueing restore..." : "Restore as new deployment"}
        </Button>
      </form>
    </div>
  );
}
