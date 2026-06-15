"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { getIncidentActionsForStatus } from "../../lib/health";
import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../../lib/auth-client";
import { Button } from "../ui/Button";

type IncidentAction = "acknowledge" | "resolve" | "close";

const ACTION_LABELS: Record<IncidentAction, string> = {
  acknowledge: "Acknowledge",
  resolve: "Resolve",
  close: "Close",
};

const ACTION_VARIANTS: Record<IncidentAction, "secondary" | "primary" | "danger" | "ghost"> = {
  acknowledge: "secondary",
  resolve: "primary",
  close: "ghost",
};

type IncidentActionButtonsProps = {
  incidentId: string;
  status: string;
};

export function IncidentActionButtons({ incidentId, status }: IncidentActionButtonsProps) {
  const router = useRouter();
  const [pendingAction, setPendingAction] = useState<IncidentAction | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const actions = getIncidentActionsForStatus(status);

  if (actions.length === 0) {
    return null;
  }

  async function runAction(action: IncidentAction) {
    setPendingAction(action);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const response = await authenticatedFetch(`/api/incidents/${incidentId}/${action}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({}),
      });
      const payload = await parseJsonResponse<{ error?: string } | null>(response);

      if (!response.ok) {
        setErrorMessage(extractAuthErrorMessage(payload, "Incident action failed.", response.status));
        return;
      }

      setSuccessMessage(`${ACTION_LABELS[action]}d incident.`);
      router.refresh();
    } catch {
      setErrorMessage("Incident action failed.");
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
      {successMessage ? (
        <div
          role="status"
          className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
        >
          {successMessage}
        </div>
      ) : null}
      <div className="flex flex-wrap gap-3">
        {actions.map((action) => (
          <Button
            key={action}
            type="button"
            variant={ACTION_VARIANTS[action]}
            onClick={() => void runAction(action)}
            disabled={pendingAction !== null}
          >
            {pendingAction === action ? `Working: ${ACTION_LABELS[action]}` : ACTION_LABELS[action]}
          </Button>
        ))}
      </div>
    </div>
  );
}
