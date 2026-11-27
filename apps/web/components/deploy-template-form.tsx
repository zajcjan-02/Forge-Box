"use client";

import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";

import type {
  AgentRecord,
  AppTemplateDeployResponse,
  AppTemplateParameterRecord,
  AppTemplateSecretDefinitionRecord,
  SecretRecord,
} from "../lib/api";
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
  parameters?: AppTemplateParameterRecord[];
  secrets?: AppTemplateSecretDefinitionRecord[];
  availableSecrets?: SecretRecord[];
};

const DEPLOYMENT_NAME_PATTERN = /^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/;
const HOSTNAME_LABEL_PATTERN = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const SAFE_PORT_MIN = 1024;
const SAFE_PORT_MAX = 49151;

type DeployRouteSecretReference = {
  secretId: string;
};

type DeployRouteRequest = {
  agentId: string;
  deploymentName: string;
  parameters: Record<string, unknown>;
  secrets: Record<string, DeployRouteSecretReference>;
};

function buildInitialParameterInputs(
  parameters: AppTemplateParameterRecord[],
): Record<string, string | boolean> {
  return Object.fromEntries(
    parameters.map((parameter) => {
      if (parameter.type === "boolean") {
        return [parameter.name, typeof parameter.default === "boolean" ? parameter.default : false];
      }
      if (typeof parameter.default === "number") {
        return [parameter.name, String(parameter.default)];
      }
      if (typeof parameter.default === "string") {
        return [parameter.name, parameter.default];
      }
      return [parameter.name, ""];
    }),
  );
}

function buildInitialSecretSelections(
  secrets: AppTemplateSecretDefinitionRecord[],
): Record<string, string> {
  return Object.fromEntries(secrets.map((secret) => [secret.name, ""]));
}

function formatParameterLabel(name: string): string {
  return name
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function validateTemplateParameter(
  parameter: AppTemplateParameterRecord,
  rawValue: string | boolean | undefined,
): { value?: unknown; error?: string } {
  if (parameter.type === "boolean") {
    if (typeof rawValue !== "boolean") {
      return { error: `${formatParameterLabel(parameter.name)} must be true or false.` };
    }
    return { value: rawValue };
  }

  if (typeof rawValue !== "string") {
    return { error: `${formatParameterLabel(parameter.name)} must be a string.` };
  }

  const trimmedValue = rawValue.trim();
  if (!trimmedValue) {
    if (parameter.required) {
      return { error: `${formatParameterLabel(parameter.name)} is required.` };
    }
    return {};
  }

  if (trimmedValue.includes("\n") || trimmedValue.includes("\r") || trimmedValue.includes("\x00")) {
    return { error: `${formatParameterLabel(parameter.name)} contains unsafe control characters.` };
  }

  switch (parameter.type) {
    case "string":
      if (parameter.max_length && trimmedValue.length > parameter.max_length) {
        return { error: `${formatParameterLabel(parameter.name)} must be ${parameter.max_length} characters or fewer.` };
      }
      return { value: trimmedValue };
    case "number": {
      const parsedValue = Number(trimmedValue);
      if (!Number.isFinite(parsedValue)) {
        return { error: `${formatParameterLabel(parameter.name)} must be a number.` };
      }
      return { value: parsedValue };
    }
    case "enum":
      if (!parameter.enum_values?.includes(trimmedValue)) {
        return { error: `${formatParameterLabel(parameter.name)} must use an allowed value.` };
      }
      return { value: trimmedValue };
    case "hostname_label": {
      const normalizedValue = trimmedValue.toLowerCase();
      if (!HOSTNAME_LABEL_PATTERN.test(normalizedValue)) {
        return { error: `${formatParameterLabel(parameter.name)} must be a safe hostname label.` };
      }
      return { value: normalizedValue };
    }
    case "slug": {
      const normalizedValue = trimmedValue.toLowerCase();
      if (!SLUG_PATTERN.test(normalizedValue)) {
        return { error: `${formatParameterLabel(parameter.name)} must be a safe slug.` };
      }
      return { value: normalizedValue };
    }
    case "port_from_safe_range": {
      const parsedValue = Number(trimmedValue);
      if (!Number.isInteger(parsedValue)) {
        return { error: `${formatParameterLabel(parameter.name)} must be an integer port.` };
      }
      if (parsedValue < SAFE_PORT_MIN || parsedValue > SAFE_PORT_MAX) {
        return {
          error: `${formatParameterLabel(parameter.name)} must be between ${SAFE_PORT_MIN} and ${SAFE_PORT_MAX}.`,
        };
      }
      return { value: parsedValue };
    }
    case "secret":
      return { error: `${formatParameterLabel(parameter.name)} must be bound through a stored secret reference.` };
    default:
      return { error: `${formatParameterLabel(parameter.name)} uses an unsupported template field.` };
  }
}

export function DeployTemplateForm({
  templateId,
  agents,
  parameters = [],
  secrets = [],
  availableSecrets = [],
}: DeployTemplateFormProps) {
  const [agentId, setAgentId] = useState(agents[0]?.id ?? "");
  const [deploymentName, setDeploymentName] = useState(`${templateId}-demo`);
  const [parameterInputs, setParameterInputs] = useState<Record<string, string | boolean>>(
    () => buildInitialParameterInputs(parameters),
  );
  const [secretSelections, setSecretSelections] = useState<Record<string, string>>(
    () => buildInitialSecretSelections(secrets),
  );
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
    const parameterPayload: Record<string, unknown> = {};
    const secretPayload: Record<string, DeployRouteSecretReference> = {};

    if (!trimmedAgentId) {
      setErrorMessage("An agent is required.");
      return;
    }

    if (!DEPLOYMENT_NAME_PATTERN.test(trimmedDeploymentName)) {
      setErrorMessage("Deployment name must use lowercase letters, numbers, and hyphens only.");
      return;
    }

    for (const parameter of parameters) {
      const result = validateTemplateParameter(parameter, parameterInputs[parameter.name]);
      if (result.error) {
        setErrorMessage(result.error);
        return;
      }
      if (result.value !== undefined) {
        parameterPayload[parameter.name] = result.value;
      }
    }

    for (const secret of secrets) {
      const secretId = secretSelections[secret.name]?.trim() ?? "";
      if (!secretId) {
        if (secret.required) {
          setErrorMessage(`${formatParameterLabel(secret.name)} is required.`);
          return;
        }
        continue;
      }
      secretPayload[secret.name] = { secretId };
    }

    setPending(true);
    setErrorMessage(null);
    setResult(null);

    try {
      const requestBody: DeployRouteRequest = {
        agentId: trimmedAgentId,
        deploymentName: trimmedDeploymentName,
        parameters: parameterPayload,
        secrets: secretPayload,
      };
      const response = await authenticatedFetch(`/api/app-templates/${templateId}/deploy`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(requestBody),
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
        {parameters.length > 0 ? (
          <fieldset className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
            <legend className="px-1 text-xs uppercase tracking-wide text-slate-500">Template Parameters</legend>
            {parameters.map((parameter) => {
              const label = formatParameterLabel(parameter.name);
              const description = parameter.description ?? (
                parameter.required ? "Required template input." : "Optional template input."
              );

              if (parameter.type === "boolean") {
                return (
                  <label
                    key={parameter.name}
                    className="flex items-start gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-4 py-3 text-sm text-slate-200"
                  >
                    <input
                      type="checkbox"
                      checked={Boolean(parameterInputs[parameter.name])}
                      onChange={(event) =>
                        setParameterInputs((current) => ({
                          ...current,
                          [parameter.name]: event.target.checked,
                        }))
                      }
                      disabled={pending}
                    />
                    <span className="space-y-1">
                      <span className="block font-medium text-white">{label}</span>
                      <span className="block text-xs leading-5 text-slate-400">{description}</span>
                    </span>
                  </label>
                );
              }

              if (parameter.type === "enum") {
                return (
                  <div key={parameter.name} className="space-y-2">
                    <label htmlFor={`parameter-${parameter.name}`} className="text-sm font-medium text-slate-200">
                      {label}
                    </label>
                    <select
                      id={`parameter-${parameter.name}`}
                      value={String(parameterInputs[parameter.name] ?? "")}
                      onChange={(event) =>
                        setParameterInputs((current) => ({
                          ...current,
                          [parameter.name]: event.target.value,
                        }))
                      }
                      disabled={pending}
                      className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
                    >
                      {!parameter.required ? <option value="">Use template default</option> : null}
                      {parameter.enum_values?.map((value) => (
                        <option key={value} value={value}>
                          {value}
                        </option>
                      ))}
                    </select>
                    <p className="text-xs leading-5 text-slate-400">{description}</p>
                  </div>
                );
              }

              return (
                <div key={parameter.name} className="space-y-2">
                  <label htmlFor={`parameter-${parameter.name}`} className="text-sm font-medium text-slate-200">
                    {label}
                  </label>
                  <input
                    id={`parameter-${parameter.name}`}
                    type={parameter.type === "number" || parameter.type === "port_from_safe_range" ? "number" : "text"}
                    value={String(parameterInputs[parameter.name] ?? "")}
                    onChange={(event) =>
                      setParameterInputs((current) => ({
                        ...current,
                        [parameter.name]: event.target.value,
                      }))
                    }
                    disabled={pending}
                    maxLength={parameter.type === "string" ? parameter.max_length : undefined}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
                  />
                  <p className="text-xs leading-5 text-slate-400">{description}</p>
                </div>
              );
            })}
          </fieldset>
        ) : null}
        {secrets.length > 0 ? (
          <fieldset className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <legend className="px-1 text-xs uppercase tracking-wide text-slate-500">Secret References</legend>
              <Link href="/secrets/new" className="text-sm font-medium text-sky-300 hover:text-sky-200">
                Create new secret
              </Link>
            </div>
            <p className="text-xs leading-5 text-slate-400">
              Stored secrets are referenced by ID only. Plaintext values are never shown in the deploy form.
            </p>
            {secrets.map((secret) => (
              <div key={secret.name} className="space-y-2">
                <label htmlFor={`secret-${secret.name}`} className="text-sm font-medium text-slate-200">
                  {formatParameterLabel(secret.name)}
                </label>
                <select
                  id={`secret-${secret.name}`}
                  value={secretSelections[secret.name] ?? ""}
                  onChange={(event) =>
                    setSecretSelections((current) => ({
                      ...current,
                      [secret.name]: event.target.value,
                    }))
                  }
                  disabled={pending}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
                >
                  <option value="">
                    {availableSecrets.length === 0 ? "No stored secrets available" : "Select a stored secret"}
                  </option>
                  {availableSecrets.map((availableSecret) => (
                    <option key={availableSecret.id} value={availableSecret.id}>
                      {`${availableSecret.name} (${availableSecret.scope})`}
                    </option>
                  ))}
                </select>
                <p className="text-xs leading-5 text-slate-400">
                  {secret.description ?? "This template input must be bound to a stored secret."}
                </p>
              </div>
            ))}
          </fieldset>
        ) : null}
        <Button type="submit" variant="primary" disabled={pending}>
          {pending ? "Deploying template..." : "Deploy template"}
        </Button>
      </form>
    </div>
  );
}
