"use client";

import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";

import type { AgentRecord, AppTemplateDeployResponse } from "../lib/api";
import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";

type DeployTemplateFormProps = {
  templateId: string;
  agents: AgentRecord[];
};

const DEPLOYMENT_NAME_PATTERN = /^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/;

export function DeployTemplateForm({ templateId, agents }: DeployTemplateFormProps) {
  const [agentId, setAgentId] = useState(agents[0]?.id ?? "");
  const [deploymentName, setDeploymentName] = useState(`${templateId}-demo`);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<AppTemplateDeployResponse | null>(null);

  if (agents.length === 0) {
    return (
      <EmptyState
        title="No agents available for deployment."
        description="Register or start an agent first, then return here to deploy a built-in template."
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
      const response = await authenticatedFetch(`/api/app-templates/${templateId}/deploy`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          agentId: trimmedAgentId,
          deploymentName: trimmedDeploymentName,
        }),
      });
      const payload = await parseJsonResponse<
        | (AppTemplateDeployResponse & { error?: string })
        | null
      >(response);

      if (!response.ok || !payload) {
        setErrorMessage(
          extractAuthErrorMessage(payload, "Template deployment request failed.", response.status),
        );
        return;
      }

      setResult(payload);
    } catch {
      setErrorMessage("Template deployment request failed.");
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
          <p className="font-medium">Template deployment job queued.</p>
          <div className="mt-3 flex flex-wrap gap-4">
            <Link href={`/deployments/${result.deployment.id}`} className="text-emerald-200 underline underline-offset-4">
              Open deployment
            </Link>
            <Link href={`/jobs/${result.job.id}`} className="text-emerald-200 underline underline-offset-4">
              Open job
            </Link>
          </div>
        </div>
      ) : null}
      <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
        <div className="space-y-2">
          <label htmlFor="agent-id" className="text-sm font-medium text-slate-200">
            Agent
          </label>
          <select
            id="agent-id"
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
          <label htmlFor="deployment-name" className="text-sm font-medium text-slate-200">
            Deployment name
          </label>
          <input
            id="deployment-name"
            type="text"
            value={deploymentName}
            onChange={(event) => setDeploymentName(event.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
          />
        </div>
        <Button type="submit" variant="primary" disabled={pending}>
          {pending ? "Deploying template..." : "Deploy template"}
        </Button>
      </form>
    </div>
  );
}
