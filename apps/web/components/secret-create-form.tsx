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

type SecretCreateResponse = {
  id?: string;
  error?: string;
};

export function SecretCreateForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [value, setValue] = useState("");
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setErrorMessage(null);

    try {
      const response = await authenticatedFetch("/api/secrets", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          name,
          description,
          value,
          scope: "global",
        }),
      });
      const payload = await parseJsonResponse<SecretCreateResponse | null>(response);

      if (!response.ok || !payload?.id) {
        setErrorMessage(
          extractAuthErrorMessage(payload, "Secret creation failed.", response.status),
        );
        return;
      }

      setValue("");
      router.push(`/secrets/${payload.id}`);
      router.refresh();
    } catch {
      setErrorMessage("Secret creation failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
        >
          {errorMessage}
        </div>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        <label className="space-y-2 text-sm text-slate-300">
          <span className="block text-xs uppercase tracking-wide text-slate-500">Name</span>
          <input
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="whoami-admin-password"
            autoComplete="off"
            disabled={pending}
          />
        </label>
        <label className="space-y-2 text-sm text-slate-300">
          <span className="block text-xs uppercase tracking-wide text-slate-500">Scope</span>
          <input
            className="w-full rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-400"
            value="global"
            disabled
            readOnly
          />
        </label>
      </div>
      <label className="space-y-2 text-sm text-slate-300">
        <span className="block text-xs uppercase tracking-wide text-slate-500">Description</span>
        <input
          className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Admin password for the parameterized Whoami template"
          autoComplete="off"
          disabled={pending}
        />
      </label>
      <label className="space-y-2 text-sm text-slate-300">
        <span className="block text-xs uppercase tracking-wide text-slate-500">Secret value</span>
        <input
          className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-slate-100"
          type="password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          autoComplete="new-password"
          disabled={pending}
        />
      </label>
      <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
        <p className="text-xs uppercase tracking-wide text-slate-500">Write-only value</p>
        <p className="mt-2 text-sm text-slate-300">
          The plaintext is accepted once, stored encrypted by the backend, then never shown again in the UI.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" disabled={pending}>
          {pending ? "Creating secret..." : "Create secret"}
        </Button>
        <Link href="/secrets" className="text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to secrets
        </Link>
      </div>
    </form>
  );
}
