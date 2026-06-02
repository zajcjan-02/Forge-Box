"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Button } from "./ui/Button";

type BackupJobActionButtonProps = {
  label: string;
  requestPath: string;
  variant?: "primary" | "secondary" | "danger" | "ghost";
  disabled?: boolean;
  successMessage: string;
};

type BackupActionResponse = {
  backup_run?: { id?: string };
  job?: { id?: string };
  error?: string;
};

export function BackupJobActionButton({
  label,
  requestPath,
  variant = "secondary",
  disabled = false,
  successMessage,
}: BackupJobActionButtonProps) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successState, setSuccessState] = useState<{ runId: string | null; jobId: string | null } | null>(null);

  async function handleClick() {
    setPending(true);
    setErrorMessage(null);
    setSuccessState(null);

    try {
      const response = await authenticatedFetch(requestPath, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({}),
      });
      const payload = await parseJsonResponse<BackupActionResponse | null>(response);
      if (!response.ok) {
        setErrorMessage(extractAuthErrorMessage(payload, "Backup action failed.", response.status));
        return;
      }

      setSuccessState({
        runId: payload?.backup_run?.id ?? null,
        jobId: payload?.job?.id ?? null,
      });
      router.refresh();
    } catch {
      setErrorMessage("Backup action failed.");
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
      {successState ? (
        <div
          role="status"
          className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
        >
          <p>{successMessage}</p>
          <div className="mt-2 flex flex-wrap gap-3">
            {successState.runId ? (
              <Link href={`/backup-runs/${successState.runId}`} className="font-medium text-emerald-200 hover:text-white">
                View run
              </Link>
            ) : null}
            {successState.jobId ? (
              <Link href={`/jobs/${successState.jobId}`} className="font-medium text-emerald-200 hover:text-white">
                View job
              </Link>
            ) : null}
          </div>
        </div>
      ) : null}
      <Button type="button" variant={variant} onClick={() => void handleClick()} disabled={disabled || pending}>
        {pending ? `Working: ${label}` : label}
      </Button>
    </div>
  );
}
