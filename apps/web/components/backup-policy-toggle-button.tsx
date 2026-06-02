"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";

type BackupPolicyToggleButtonProps = {
  policyId: string;
  enabled: boolean;
};

type BackupPolicyToggleResponse = {
  enabled?: boolean;
  error?: string;
};

export function BackupPolicyToggleButton({ policyId, enabled }: BackupPolicyToggleButtonProps) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleClick() {
    setPending(true);
    setErrorMessage(null);

    try {
      const response = await authenticatedFetch(`/api/backup-policies/${policyId}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ enabled: !enabled }),
      });
      const payload = await parseJsonResponse<BackupPolicyToggleResponse | null>(response);
      if (!response.ok) {
        setErrorMessage(
          extractAuthErrorMessage(payload, "Backup policy update failed.", response.status),
        );
        return;
      }

      router.refresh();
    } catch {
      setErrorMessage("Backup policy update failed.");
    } finally {
      setPending(false);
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
      <Button type="button" variant={enabled ? "secondary" : "primary"} onClick={() => void handleClick()} disabled={pending}>
        {pending ? "Updating policy" : enabled ? "Disable policy" : "Enable policy"}
      </Button>
    </div>
  );
}
