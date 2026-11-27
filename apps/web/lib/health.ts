import type { AlertRuleTypeValue, HealthSnapshotRecord, IncidentStatusValue } from "./api-types";

export const CURATED_ALERT_RULE_TYPES: Array<{
  value: AlertRuleTypeValue;
  label: string;
  description: string;
  targetTypes: string[];
  thresholdKind: "none" | "stale_after_seconds";
}> = [
  {
    value: "agent_stale",
    label: "Agent stale",
    description: "Opens when an agent heartbeat is older than the allowed threshold.",
    targetTypes: ["agent"],
    thresholdKind: "stale_after_seconds",
  },
  {
    value: "deployment_not_running",
    label: "Deployment not running",
    description: "Opens when a managed deployment reports a non-running state.",
    targetTypes: ["deployment"],
    thresholdKind: "none",
  },
  {
    value: "job_failed",
    label: "Job failed",
    description: "Opens when the latest terminal job for an agent or deployment failed.",
    targetTypes: ["agent", "deployment"],
    thresholdKind: "none",
  },
  {
    value: "backup_failed",
    label: "Backup failed",
    description: "Opens when the latest backup run ended in failure.",
    targetTypes: ["agent", "deployment", "backup_run"],
    thresholdKind: "none",
  },
  {
    value: "restore_failed",
    label: "Restore failed",
    description: "Opens when the latest restore run ended in failure.",
    targetTypes: ["agent", "restore_run"],
    thresholdKind: "none",
  },
];

export const INCIDENT_STATUS_OPTIONS = [
  "open",
  "acknowledged",
  "resolved",
  "closed",
  "muted",
] as const satisfies readonly IncidentStatusValue[];

export const INCIDENT_SEVERITY_OPTIONS = ["info", "warning", "error", "critical"] as const;

export const INCIDENT_TARGET_TYPE_OPTIONS = [
  "agent",
  "deployment",
  "node",
  "backup_run",
  "restore_run",
] as const;

export function formatHealthTargetType(targetType: string): string {
  switch (targetType) {
    case "backup_run":
      return "Backup run";
    case "restore_run":
      return "Restore run";
    case "gateway_route":
      return "Gateway route";
    default:
      return targetType.replaceAll("_", " ").replace(/\b\w/g, (value) => value.toUpperCase());
  }
}

export function formatAlertRuleType(ruleType: string): string {
  const option = CURATED_ALERT_RULE_TYPES.find((candidate) => candidate.value === ruleType);
  if (option) {
    return option.label;
  }
  return ruleType.replaceAll("_", " ").replace(/\b\w/g, (value) => value.toUpperCase());
}

export function buildHealthTargetHref(targetType: string, targetId: string): string | null {
  switch (targetType) {
    case "node":
      return `/nodes/${targetId}`;
    case "agent":
      return `/agents/${targetId}`;
    case "deployment":
      return `/deployments/${targetId}`;
    case "backup_run":
      return `/backup-runs/${targetId}`;
    case "restore_run":
      return `/restore-runs/${targetId}`;
    default:
      return null;
  }
}

export function isProblemHealthStatus(status: string): boolean {
  return status !== "healthy";
}

export function getIncidentActionsForStatus(status: string): Array<"acknowledge" | "resolve" | "close"> {
  switch (status) {
    case "open":
      return ["acknowledge", "resolve"];
    case "acknowledged":
    case "muted":
      return ["resolve"];
    case "resolved":
      return ["close"];
    default:
      return [];
  }
}

export function summarizeHealthSnapshots(snapshots: HealthSnapshotRecord[]) {
  const latestByTarget = new Map<string, HealthSnapshotRecord>();
  for (const snapshot of snapshots) {
    const key = `${snapshot.target_type}:${snapshot.target_id}`;
    if (!latestByTarget.has(key)) {
      latestByTarget.set(key, snapshot);
    }
  }

  const counts = {
    healthy: 0,
    degraded: 0,
    unhealthy: 0,
    stale: 0,
    unknown: 0,
  };

  for (const snapshot of latestByTarget.values()) {
    if (snapshot.status === "healthy") {
      counts.healthy += 1;
    } else if (snapshot.status === "degraded") {
      counts.degraded += 1;
    } else if (snapshot.status === "unhealthy" || snapshot.status === "check_failed") {
      counts.unhealthy += 1;
    } else if (snapshot.status === "stale") {
      counts.stale += 1;
    } else {
      counts.unknown += 1;
    }
  }

  return {
    latestSnapshots: Array.from(latestByTarget.values()),
    counts,
  };
}
