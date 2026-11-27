import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { Badge } from "../../components/ui/Badge";
import { getAuditEvents, type AuditEventFilters } from "../../lib/api";
import {
  AUDIT_ACTOR_TYPE_OPTIONS,
  AUDIT_OUTCOME_OPTIONS,
  AUDIT_RESOURCE_TYPE_OPTIONS,
  AUDIT_SEVERITY_OPTIONS,
  formatAuditActor,
  formatAuditResource,
  getSingleSearchParam,
} from "../../lib/audit";
import { sanitizeTextForDisplay } from "../../lib/safe-display";

type ActivityPageProps = {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
};

function buildFilters(
  searchParams: Record<string, string | string[] | undefined> | undefined,
): AuditEventFilters {
  return {
    eventType: getSingleSearchParam(searchParams?.event_type),
    actorType: getSingleSearchParam(searchParams?.actor_type),
    actorId: getSingleSearchParam(searchParams?.actor_id),
    resourceType: getSingleSearchParam(searchParams?.resource_type),
    resourceId: getSingleSearchParam(searchParams?.resource_id),
    outcome: getSingleSearchParam(searchParams?.outcome),
    severity: getSingleSearchParam(searchParams?.severity),
    correlationId: getSingleSearchParam(searchParams?.correlation_id),
  };
}

function hasActiveFilters(filters: AuditEventFilters): boolean {
  return Object.values(filters).some((value) => typeof value === "string" && value.trim().length > 0);
}

export default async function ActivityPage({ searchParams }: ActivityPageProps) {
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const filters = buildFilters(resolvedSearchParams);
  const response = await getAuditEvents(filters);
  const events = response.data ?? [];
  const scopedFilters = [
    filters.actorId ? { label: "Actor ID", value: filters.actorId } : null,
    filters.resourceId ? { label: "Resource ID", value: filters.resourceId } : null,
    filters.correlationId ? { label: "Correlation ID", value: filters.correlationId } : null,
  ].filter((value): value is { label: string; value: string } => value !== null);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Activity"
        description="Newest-first audit events across templates, secrets, jobs, deployments, backups, restores, and agent lifecycle actions."
        actions={
          hasActiveFilters(filters) ? (
            <Link href="/activity" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Clear filters
            </Link>
          ) : undefined
        }
      />
      <Card
        title="Filters"
        description="Filter by exact audit event type plus actor, resource, outcome, or severity. Resource, actor, and correlation IDs from linked pages stay scoped automatically."
      >
        <form method="GET" className="space-y-4">
          {filters.actorId ? <input type="hidden" name="actor_id" defaultValue={filters.actorId} /> : null}
          {filters.resourceId ? <input type="hidden" name="resource_id" defaultValue={filters.resourceId} /> : null}
          {filters.correlationId ? (
            <input type="hidden" name="correlation_id" defaultValue={filters.correlationId} />
          ) : null}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Event Type</span>
              <input
                type="text"
                name="event_type"
                defaultValue={filters.eventType ?? ""}
                placeholder="job.created"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              />
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Actor Type</span>
              <select
                name="actor_type"
                defaultValue={filters.actorType ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any actor</option>
                {AUDIT_ACTOR_TYPE_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Resource Type</span>
              <select
                name="resource_type"
                defaultValue={filters.resourceType ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any resource</option>
                {AUDIT_RESOURCE_TYPE_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Outcome</span>
              <select
                name="outcome"
                defaultValue={filters.outcome ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any outcome</option>
                {AUDIT_OUTCOME_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Severity</span>
              <select
                name="severity"
                defaultValue={filters.severity ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any severity</option>
                {AUDIT_SEVERITY_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {scopedFilters.length > 0 ? (
            <div className="space-y-2">
              <p className="text-xs uppercase tracking-wide text-slate-500">Scoped filters</p>
              <div className="flex flex-wrap gap-2">
                {scopedFilters.map((filter) => (
                  <Badge key={`${filter.label}:${filter.value}`} variant="accent">
                    {`${filter.label}: ${sanitizeTextForDisplay(filter.value)}`}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}
          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              className="inline-flex items-center justify-center rounded-xl border border-sky-400/40 bg-sky-400/15 px-4 py-2 text-sm font-medium text-sky-100 transition hover:border-sky-300/60 hover:bg-sky-400/20 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
            >
              Apply filters
            </button>
            <Link
              href="/activity"
              className="inline-flex items-center justify-center rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-slate-600 hover:bg-slate-800"
            >
              Reset
            </Link>
          </div>
        </form>
      </Card>
      {response.error ? (
        <ErrorState
          title="Activity could not be loaded."
          message={response.error}
        />
      ) : events.length === 0 ? (
        <EmptyState
          title="No activity events found."
          description="Adjust the filters or trigger more system activity to populate the audit timeline."
        />
      ) : (
        <Card title="Audit Timeline" description="Latest audit events with actor, resource, outcome, and correlation context.">
          <DataTable aria-label="Activity events">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Time</th>
                <th className="px-4 py-3 font-medium">Event</th>
                <th className="px-4 py-3 font-medium">Actor</th>
                <th className="px-4 py-3 font-medium">Resource</th>
                <th className="px-4 py-3 font-medium">Outcome</th>
                <th className="px-4 py-3 font-medium">Severity</th>
                <th className="px-4 py-3 font-medium">Message</th>
                <th className="px-4 py-3 font-medium">Correlation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {events.map((event) => (
                <tr key={event.id} className="align-top hover:bg-slate-900/70">
                  <td className="px-4 py-4 font-mono text-xs text-slate-400">{event.created_at}</td>
                  <td className="px-4 py-4">
                    <div className="space-y-1">
                      <Link href={`/activity/${event.id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                        {event.event_type}
                      </Link>
                      <p className="font-mono text-[11px] text-slate-500">{event.id}</p>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <div className="space-y-1">
                      <p className="text-sm text-slate-200">{sanitizeTextForDisplay(formatAuditActor(event))}</p>
                      <p className="text-xs text-slate-500">
                        {event.actor_id
                          ? `${event.actor_type} / ${sanitizeTextForDisplay(event.actor_id)}`
                          : event.actor_type}
                      </p>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <div className="space-y-1">
                      <p className="text-sm text-slate-200">{sanitizeTextForDisplay(formatAuditResource(event))}</p>
                      <p className="text-xs text-slate-500">
                        {event.resource_id
                          ? `${event.resource_type} / ${sanitizeTextForDisplay(event.resource_id)}`
                          : event.resource_type}
                      </p>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <StatusBadge status={event.outcome} />
                  </td>
                  <td className="px-4 py-4">
                    <StatusBadge status={event.severity} />
                  </td>
                  <td className="px-4 py-4">
                    <p className="max-w-xl text-sm leading-6 text-slate-200">
                      {sanitizeTextForDisplay(event.message)}
                    </p>
                  </td>
                  <td className="px-4 py-4">
                    {event.correlation_id ? (
                      <span className="font-mono text-xs text-slate-300">
                        {sanitizeTextForDisplay(event.correlation_id)}
                      </span>
                    ) : (
                      <span className="text-xs text-slate-500">not recorded</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
