"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";

type LocalNodeAction = "refresh-host-info" | "refresh-metrics";

export type LocalNodeActionButtonConfig = {
  action: LocalNodeAction;
  label: string;
};

type LocalNodeActionButtonsProps = {
  actions: LocalNodeActionButtonConfig[];
};

export function LocalNodeActionButtons({ actions }: LocalNodeActionButtonsProps) {
  const router = useRouter();
  const [pendingAction, setPendingAction] = useState<LocalNodeAction | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function runAction(config: LocalNodeActionButtonConfig) {
    setPendingAction(config.action);
    setErrorMessage(null);

    try {
      const response = await authenticatedFetch(`/api/node-actions/${config.action}`, {
        method: "POST",
      });
      const payload = await parseJsonResponse<{ error?: string } | null>(response);

      if (!response.ok) {
        setErrorMessage(extractAuthErrorMessage(payload, "Node action failed.", response.status));
        return;
      }

      router.refresh();
    } catch {
      setErrorMessage("Node action failed.");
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
      <div className="flex flex-wrap gap-3">
        {actions.map((config) => (
          <Button
            key={config.action}
            type="button"
            variant="secondary"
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
