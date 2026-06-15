"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import type {
  AgentRecord,
  BackupRunRecord,
  DeploymentRecord,
  RestoreRunRecord,
} from "../../lib/api-types";
import {
  authenticatedFetch,
  extractAuthErrorMessage,
  parseJsonResponse,
} from "../../lib/auth-client";
import { CURATED_ALERT_RULE_TYPES, formatAlertRuleType, formatHealthTargetType } from "../../lib/health";
import { Button } from "../ui/Button";

type AlertRuleCreateFormProps = {
  agents: AgentRecord[];
  deployments: DeploymentRecord[];
  backupRuns: BackupRunRecord[];
  restoreRuns: RestoreRunRecord[];
};

type TargetOption = {
  id: string;
  label: string;
};

type RuleTypeValue = (typeof CURATED_ALERT_RULE_TYPES)[number]["value"];

function targetOptionsByType({
  agents,
  deployments,
  backupRuns,
  restoreRuns,
}: AlertRuleCreateFormProps): Record<string, TargetOption[]> {
  return {
    agent: agents.map((agent) => ({ id: agent.id, label: agent.name })),
    deployment: deployments.map((deployment) => ({ id: deployment.id, label: deployment.name })),
    backup_run: backupRuns.map((run) => ({ id: run.id, label: run.artifact_name })),
    restore_run: restoreRuns.map((run) => ({ id: run.id, label: run.new_deployment_name })),
  };
}

export function AlertRuleCreateForm(props: AlertRuleCreateFormProps) {
  const [ruleType, setRuleType] = useState<RuleTypeValue>("agent_stale");
  const [targetType, setTargetType] = useState("agent");
  const [targetId, setTargetId] = useState(props.agents[0]?.id ?? "");
  const [name, setName] = useState("Agent stale");
  const [severity, setSeverity] = useState("warning");
  const [cooldownSeconds, setCooldownSeconds] = useState("300");
  const [staleAfterSeconds, setStaleAfterSeconds] = useState("300");
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successState, setSuccessState] = useState<{ id: string; name: string } | null>(null);

  const targetsByType = useMemo(() => targetOptionsByType(props), [props]);
  const selectedRule = CURATED_ALERT_RULE_TYPES.find((candidate) => candidate.value === ruleType) ?? CURATED_ALERT_RULE_TYPES[0];
  const allowedTargetTypes = selectedRule.targetTypes;
  const targetOptions = targetsByType[targetType] ?? [];

  function handleRuleTypeChange(nextRuleType: RuleTypeValue) {
    const nextRule = CURATED_ALERT_RULE_TYPES.find((candidate) => candidate.value === nextRuleType) ?? CURATED_ALERT_RULE_TYPES[0];
    const nextTargetType = nextRule.targetTypes[0] ?? "agent";
    const nextTargetOptions = targetsByType[nextTargetType] ?? [];

    setRuleType(nextRuleType);
    setTargetType(nextTargetType);
    setTargetId(nextTargetOptions[0]?.id ?? "");
    setName(formatAlertRuleType(nextRuleType));
    setSuccessState(null);
    setErrorMessage(null);
  }

  function handleTargetTypeChange(nextTargetType: string) {
    const nextTargetOptions = targetsByType[nextTargetType] ?? [];
    setTargetType(nextTargetType);
    setTargetId(nextTargetOptions[0]?.id ?? "");
    setSuccessState(null);
    setErrorMessage(null);
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setErrorMessage(null);
    setSuccessState(null);

    const normalizedName = name.trim();
    const normalizedCooldown = Number.parseInt(cooldownSeconds, 10);
    const normalizedStaleAfter = Number.parseInt(staleAfterSeconds, 10);

    if (!normalizedName) {
      setErrorMessage("Rule name is required.");
      setPending(false);
      return;
    }
    if (!targetId) {
      setErrorMessage("A target is required for the selected rule type.");
      setPending(false);
      return;
    }
    if (!Number.isInteger(normalizedCooldown) || normalizedCooldown < 0) {
      setErrorMessage("Cooldown seconds must be a non-negative integer.");
      setPending(false);
      return;
    }
    if (selectedRule.thresholdKind === "stale_after_seconds" && (!Number.isInteger(normalizedStaleAfter) || normalizedStaleAfter < 1)) {
      setErrorMessage("Stale after seconds must be greater than or equal to 1.");
      setPending(false);
      return;
    }

    const threshold =
      selectedRule.thresholdKind === "stale_after_seconds"
        ? { staleAfterSeconds: normalizedStaleAfter }
        : {};

    try {
      const response = await authenticatedFetch("/api/alert-rules", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          name: normalizedName,
          ruleType,
          severity,
          targetType,
          targetId,
          cooldownSeconds: normalizedCooldown,
          threshold,
        }),
      });
      const payload = await parseJsonResponse<{ error?: string; id?: string; name?: string } | null>(response);

      if (!response.ok || !payload?.id) {
        setErrorMessage(extractAuthErrorMessage(payload, "Alert rule creation failed.", response.status));
        return;
      }

      setSuccessState({
        id: payload.id,
        name: payload.name ?? normalizedName,
      });
    } catch {
      setErrorMessage("Alert rule creation failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4 text-sm text-slate-300">
        <p className="font-medium text-white">Safe rule surface only</p>
        <p className="mt-2 text-slate-400">
          Custom commands, external URLs, raw JSON threshold editors, and arbitrary hosts are intentionally not exposed here.
        </p>
      </div>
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
          <p>{`Created alert rule ${successState.name}.`}</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <Link href={`/alert-rules/${successState.id}`} className="font-medium text-emerald-200 hover:text-white">
              Open alert rule
            </Link>
            <Link href="/alert-rules" className="font-medium text-emerald-200 hover:text-white">
              Back to alert rules
            </Link>
          </div>
        </div>
      ) : null}
      <form onSubmit={(event) => void handleSubmit(event)} className="space-y-5">
        <div className="grid gap-4 md:grid-cols-2">
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Rule type</span>
            <select
              aria-label="Rule type"
              value={ruleType}
              onChange={(event) => handleRuleTypeChange(event.target.value as RuleTypeValue)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            >
              {CURATED_ALERT_RULE_TYPES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Rule name</span>
            <input
              aria-label="Rule name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            />
          </label>
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Severity</span>
            <select
              aria-label="Severity"
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            >
              <option value="warning">warning</option>
              <option value="error">error</option>
              <option value="critical">critical</option>
            </select>
          </label>
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Cooldown seconds</span>
            <input
              aria-label="Cooldown seconds"
              type="number"
              min={0}
              step={1}
              value={cooldownSeconds}
              onChange={(event) => setCooldownSeconds(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            />
          </label>
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Target type</span>
            <select
              aria-label="Target type"
              value={targetType}
              onChange={(event) => handleTargetTypeChange(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            >
              {allowedTargetTypes.map((option) => (
                <option key={option} value={option}>
                  {formatHealthTargetType(option)}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-2 text-sm text-slate-300">
            <span className="block text-xs uppercase tracking-wide text-slate-500">Target</span>
            <select
              aria-label="Target"
              value={targetId}
              onChange={(event) => setTargetId(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
            >
              {targetOptions.length === 0 ? (
                <option value="">No available targets</option>
              ) : (
                targetOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))
              )}
            </select>
          </label>
          {selectedRule.thresholdKind === "stale_after_seconds" ? (
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Stale after seconds</span>
              <input
                aria-label="Stale after seconds"
                type="number"
                min={1}
                step={1}
                value={staleAfterSeconds}
                onChange={(event) => setStaleAfterSeconds(event.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              />
            </label>
          ) : null}
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4 text-sm text-slate-300">
          <p className="font-medium text-white">{selectedRule.label}</p>
          <p className="mt-2 text-slate-400">{selectedRule.description}</p>
        </div>
        <Button type="submit" variant="primary" disabled={pending || targetOptions.length === 0}>
          {pending ? "Creating alert rule..." : "Create alert rule"}
        </Button>
      </form>
    </div>
  );
}
