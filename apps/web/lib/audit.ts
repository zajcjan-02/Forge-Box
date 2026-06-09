import type {
  AuditActorTypeValue,
  AuditEventFilters,
  AuditEventRecord,
  AuditOutcomeValue,
  AuditResourceTypeValue,
  AuditSeverityValue,
} from "./api-types";

export const AUDIT_ACTOR_TYPE_OPTIONS: AuditActorTypeValue[] = [
  "user",
  "agent",
  "system",
  "anonymous",
  "unknown",
];

export const AUDIT_RESOURCE_TYPE_OPTIONS: AuditResourceTypeValue[] = [
  "node",
  "agent",
  "job",
  "deployment",
  "gateway_route",
  "app_template",
  "backup_policy",
  "backup_run",
  "restore_run",
  "secret",
  "user",
  "session",
  "auth",
  "system",
];

export const AUDIT_OUTCOME_OPTIONS: AuditOutcomeValue[] = [
  "success",
  "failure",
  "denied",
  "validation_error",
  "not_found",
  "conflict",
  "cancelled",
  "unknown",
];

export const AUDIT_SEVERITY_OPTIONS: AuditSeverityValue[] = [
  "debug",
  "info",
  "warning",
  "error",
  "critical",
];

type ActivityHrefFilters = Pick<
  AuditEventFilters,
  | "eventType"
  | "actorType"
  | "actorId"
  | "resourceType"
  | "resourceId"
  | "outcome"
  | "severity"
  | "correlationId"
>;

export function buildActivityHref(filters?: ActivityHrefFilters): string {
  const searchParams = new URLSearchParams();

  if (filters?.eventType) {
    searchParams.set("event_type", filters.eventType);
  }
  if (filters?.actorType) {
    searchParams.set("actor_type", filters.actorType);
  }
  if (filters?.actorId) {
    searchParams.set("actor_id", filters.actorId);
  }
  if (filters?.resourceType) {
    searchParams.set("resource_type", filters.resourceType);
  }
  if (filters?.resourceId) {
    searchParams.set("resource_id", filters.resourceId);
  }
  if (filters?.outcome) {
    searchParams.set("outcome", filters.outcome);
  }
  if (filters?.severity) {
    searchParams.set("severity", filters.severity);
  }
  if (filters?.correlationId) {
    searchParams.set("correlation_id", filters.correlationId);
  }

  const suffix = searchParams.toString();
  return suffix ? `/activity?${suffix}` : "/activity";
}

export function formatAuditActor(event: Pick<AuditEventRecord, "actor_display" | "actor_id" | "actor_type">): string {
  return event.actor_display?.trim() || event.actor_id?.trim() || event.actor_type;
}

export function formatAuditResource(
  event: Pick<AuditEventRecord, "resource_id" | "resource_type">,
): string {
  return event.resource_id ? `${event.resource_type}:${event.resource_id}` : event.resource_type;
}

export function getSingleSearchParam(
  value: string | string[] | undefined,
): string | undefined {
  if (Array.isArray(value)) {
    return value[0] ?? undefined;
  }

  return value ?? undefined;
}
