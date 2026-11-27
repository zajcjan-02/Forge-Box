import { Badge } from "../ui/Badge";

const STATUS_VARIANTS: Record<string, "neutral" | "accent" | "success" | "warning" | "danger"> = {
  online: "success",
  stale: "warning",
  offline: "danger",
  unknown: "neutral",
  queued: "neutral",
  dispatched: "accent",
  running: "accent",
  succeeded: "success",
  failed: "danger",
  cancelled: "warning",
  rejected: "warning",
  pending: "neutral",
  active: "success",
  disabled: "warning",
  deploying: "accent",
  refreshing: "accent",
  stopped: "warning",
  restarting: "accent",
  removing: "warning",
  removed: "neutral",
  ok: "success",
  unavailable: "danger",
  unexpected_response: "warning",
  healthy: "success",
  degraded: "warning",
  unhealthy: "danger",
  check_failed: "danger",
  open: "danger",
  acknowledged: "warning",
  resolved: "success",
  closed: "neutral",
  muted: "warning",
  success: "success",
  failure: "danger",
  denied: "warning",
  validation_error: "warning",
  not_found: "neutral",
  conflict: "warning",
  debug: "neutral",
  info: "accent",
  warning: "warning",
  error: "danger",
  critical: "danger",
};

type StatusBadgeProps = {
  status: string | null | undefined;
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const label = status ?? "unknown";
  return <Badge variant={STATUS_VARIANTS[label] ?? "neutral"}>{label}</Badge>;
}
