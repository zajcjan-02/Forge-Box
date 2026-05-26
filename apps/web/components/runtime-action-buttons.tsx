"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "./ui/Button";

type RuntimeActionKind =
  | "inspect"
  | "deploy"
  | "list"
  | "refresh"
  | "start"
  | "stop"
  | "restart"
  | "remove";

export type RuntimeActionButtonConfig = {
  action: RuntimeActionKind;
  label: string;
  requestPath: string;
  requestBody?: Record<string, string>;
};

type RuntimeActionButtonsProps = {
  actions: RuntimeActionButtonConfig[];
};

const ACTION_VARIANTS: Record<RuntimeActionKind, "primary" | "secondary" | "danger" | "ghost"> = {
  inspect: "secondary",
  deploy: "primary",
  list: "ghost",
  refresh: "secondary",
  start: "primary",
  stop: "secondary",
  restart: "secondary",
  remove: "danger",
};

type ActionSuccessState = {
  label: string;
  jobId: string | null;
  deploymentId: string | null;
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

export function RuntimeActionButtons({ actions }: RuntimeActionButtonsProps) {
  const [pendingAction, setPendingAction] = useState<RuntimeActionKind | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successState, setSuccessState] = useState<ActionSuccessState | null>(null);

  async function runAction(config: RuntimeActionButtonConfig) {
    setPendingAction(config.action);
    setErrorMessage(null);
    setSuccessState(null);

    try {
      const response = await fetch(config.requestPath, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(config.requestBody ?? {}),
      });
      const payload = (await response.json().catch(() => null)) as
        | { error?: string; job?: { id?: string }; deployment?: { id?: string } }
        | null;

      if (!response.ok) {
        setErrorMessage(getErrorMessage(payload, "Runtime action failed."));
        return;
      }

      setSuccessState({
        label: config.label,
        jobId: payload?.job?.id ?? null,
        deploymentId: payload?.deployment?.id ?? null,
      });
    } catch {
      setErrorMessage("Runtime action failed.");
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <div className="space-y-3">
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
        >
          {errorMessage}
        </div>
      ) : null}
      {successState ? (
        <div
          role="status"
          className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
        >
          <p>{`${successState.label} queued.`}</p>
          <div className="mt-2 flex flex-wrap gap-3">
            {successState.jobId ? (
              <Link href={`/jobs/${successState.jobId}`} className="font-medium text-emerald-200 hover:text-white">
                View job
              </Link>
            ) : null}
            {successState.deploymentId ? (
              <Link
                href={`/deployments/${successState.deploymentId}`}
                className="font-medium text-emerald-200 hover:text-white"
              >
                View deployment
              </Link>
            ) : null}
          </div>
        </div>
      ) : null}
      <div className="flex flex-wrap gap-3">
        {actions.map((config) => (
          <Button
            key={config.action}
            type="button"
            variant={ACTION_VARIANTS[config.action]}
            onClick={() => void runAction(config)}
            disabled={pendingAction !== null}
          >
            {pendingAction === config.action ? `Working: ${config.label}` : config.label}
          </Button>
        ))}
      </div>
    </div>
  );
}
