"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

type RuntimeActionKind = "inspect" | "deploy" | "list" | "stop" | "remove";
type RuntimeSuccessTarget = "job" | "deployment";

export type RuntimeActionButtonConfig = {
  action: RuntimeActionKind;
  label: string;
  successTarget: RuntimeSuccessTarget;
};

type RuntimeActionButtonsProps = {
  agentId: string;
  actions: RuntimeActionButtonConfig[];
};

function getErrorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const candidate = payload as { error?: unknown };
    if (typeof candidate.error === "string") {
      return candidate.error;
    }
  }
  return fallback;
}

export function RuntimeActionButtons({ agentId, actions }: RuntimeActionButtonsProps) {
  const router = useRouter();
  const [pendingAction, setPendingAction] = useState<RuntimeActionKind | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function runAction(config: RuntimeActionButtonConfig) {
    setPendingAction(config.action);
    setErrorMessage(null);

    try {
      const response = await fetch(`/api/runtime-actions/${config.action}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ agentId }),
      });
      const payload = (await response.json().catch(() => null)) as
        | { error?: string; job?: { id?: string }; deployment?: { id?: string } }
        | null;

      if (!response.ok) {
        setErrorMessage(getErrorMessage(payload, "Runtime action failed."));
        return;
      }

      if (config.successTarget === "job" && payload?.job?.id) {
        router.push(`/jobs/${payload.job.id}`);
        return;
      }

      if (config.successTarget === "deployment" && payload?.deployment?.id) {
        router.push(`/deployments/${payload.deployment.id}`);
        return;
      }

      setErrorMessage("Runtime action completed, but the UI could not determine where to navigate next.");
    } catch {
      setErrorMessage("Runtime action failed.");
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <div>
      {errorMessage ? (
        <p role="alert">{errorMessage}</p>
      ) : null}
      {actions.map((config) => (
        <p key={config.action}>
          <button
            type="button"
            onClick={() => void runAction(config)}
            disabled={pendingAction !== null}
          >
            {pendingAction === config.action ? `Working: ${config.label}` : config.label}
          </button>
        </p>
      ))}
    </div>
  );
}
