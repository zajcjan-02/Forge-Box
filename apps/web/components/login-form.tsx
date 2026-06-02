"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import type { FormEvent } from "react";

import { login } from "../lib/auth-client";
import { sanitizeNextPath } from "../lib/auth-navigation";
import { Button } from "./ui/Button";

type LoginFormProps = {
  nextPath?: string | null;
  reason?: string | null;
};

function getReasonMessage(reason: string | null | undefined): string | null {
  switch (reason) {
    case "auth-required":
      return "Sign in to access ForgeBox.";
    case "session-expired":
      return "Your session expired. Sign in again.";
    default:
      return null;
  }
}

export function LoginForm({ nextPath, reason }: LoginFormProps) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setErrorMessage(null);

    const result = await login(email.trim(), password);

    if (!result.data) {
      setErrorMessage(result.error ?? "Invalid credentials.");
      setPending(false);
      return;
    }

    router.replace(sanitizeNextPath(nextPath));
    router.refresh();
  }

  return (
    <div className="min-h-screen bg-slate-950 px-4 py-12 text-slate-100">
      <div className="mx-auto max-w-md space-y-6">
        <div className="space-y-3">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-2xl border border-sky-400/30 bg-sky-400/10 text-sm font-semibold text-sky-300">
            FB
          </div>
          <div className="space-y-2">
            <h1 className="text-3xl font-semibold tracking-tight text-white">Sign in to ForgeBox</h1>
            <p className="text-sm leading-6 text-slate-400">
              Use the bootstrap admin account or another existing ForgeBox user to access the protected dashboard.
            </p>
          </div>
        </div>
        {getReasonMessage(reason) ? (
          <div
            role="status"
            className="rounded-2xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-100"
          >
            {getReasonMessage(reason)}
          </div>
        ) : null}
        {errorMessage ? (
          <div
            role="alert"
            className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100"
          >
            {errorMessage}
          </div>
        ) : null}
        <form
          className="space-y-5 rounded-3xl border border-slate-800 bg-slate-900/60 p-6 shadow-2xl shadow-black/20"
          onSubmit={(event) => void handleSubmit(event)}
        >
          <label className="block space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-[0.2em] text-slate-500">Email</span>
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
              placeholder="admin@example.com"
              required
            />
          </label>
          <label className="block space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-[0.2em] text-slate-500">Password</span>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
              required
            />
          </label>
          <Button type="submit" variant="primary" disabled={pending} className="w-full">
            {pending ? "Signing in..." : "Sign in"}
          </Button>
        </form>
      </div>
    </div>
  );
}
