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
  deploying: "accent",
  stopped: "warning",
  removing: "warning",
  removed: "neutral",
  debug: "neutral",
  info: "accent",
  warning: "warning",
  error: "danger",
};

type StatusBadgeProps = {
  status: string | null | undefined;
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const label = status ?? "unknown";
  return <Badge variant={STATUS_VARIANTS[label] ?? "neutral"}>{label}</Badge>;
}
