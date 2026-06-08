"use client";

import { useState } from "react";

import type { SecretRecord } from "../lib/api";
import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../lib/auth-client";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";

type SecretDetailPanelProps = {
  initialSecret: SecretRecord;
};

function formatDeletedStatus(secret: SecretRecord): {
  label: string;
  variant: "success" | "warning";
} {
  if (secret.deleted_at) {
    return { label: "Deleted", variant: "warning" };
  }
  return { label: "Active", variant: "success" };
}

export function SecretDetailPanel({ initialSecret }: SecretDetailPanelProps) {
  const [secret, setSecret] = useState(initialSecret);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  async function handleDelete() {
    setPending(true);
    setErrorMessage(null);
    setStatusMessage(null);

    try {
      const response = await authenticatedFetch(`/api/secrets/${secret.id}`, {
        method: "DELETE",
      });
      const payload = await parseJsonResponse<(SecretRecord & { error?: string }) | null>(response);

      if (!response.ok || !payload?.id) {
        setErrorMessage(
          extractAuthErrorMessage(payload, "Secret deletion failed.", response.status),
        );
        return;
      }

      setSecret(payload);
      setStatusMessage("Secret deleted. The value remains hidden and the secret can no longer be reused.");
    } catch {
      setErrorMessage("Secret deletion failed.");
    } finally {
      setPending(false);
    }
  }

  const deletedStatus = formatDeletedStatus(secret);

  return (
    <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
      <Card title="Overview" description="Secret metadata only. Plaintext, ciphertext, and token hashes are never exposed.">
        <dl className="grid gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Name</dt>
            <dd className="mt-1 text-sm text-slate-200">{secret.name}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Scope</dt>
            <dd className="mt-2">
              <Badge variant="accent">{secret.scope}</Badge>
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Description</dt>
            <dd className="mt-1 text-sm text-slate-300">{secret.description ?? "Not provided"}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Deleted status</dt>
            <dd className="mt-2">
              <Badge variant={deletedStatus.variant}>{deletedStatus.label}</Badge>
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Created</dt>
            <dd className="mt-1 text-sm text-slate-300">{secret.created_at}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Last used</dt>
            <dd className="mt-1 text-sm text-slate-300">{secret.last_used_at ?? "Not used yet"}</dd>
          </div>
        </dl>
      </Card>
      <Card title="Actions" description="Stored values are write-only. Deleting the secret revokes future template bindings without revealing the value.">
        <div className="space-y-4">
          {errorMessage ? (
            <div
              role="alert"
              className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
            >
              {errorMessage}
            </div>
          ) : null}
          {statusMessage ? (
            <div
              role="status"
              className="rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100"
            >
              {statusMessage}
            </div>
          ) : null}
          <Button
            type="button"
            variant="danger"
            disabled={pending || secret.deleted_at !== null}
            onClick={() => void handleDelete()}
          >
            {secret.deleted_at ? "Secret deleted" : pending ? "Deleting secret..." : "Delete secret"}
          </Button>
          <p className="text-sm leading-6 text-slate-400">
            Existing deployment records stay redacted. Deletion only affects future secret selection and template deploys.
          </p>
        </div>
      </Card>
    </div>
  );
}
